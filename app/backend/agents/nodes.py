"""The steps of a scan. Each one is a LangGraph node: it gets the state, returns what it changed.

    intake -> scout -> [secrets | access_control | app_security | dependencies | quality] -> verifier -> report
                        (these five run at the same time)

Every specialist works the same way:
    1. run its rule check (fast, exact, free)               -> rule findings
    2. if AI is allowed: run its agent with the rule findings as a starting point
       - the agent reviews each rule finding (keep / lower / drop) and
       - hunts for new problems, reading code with its tools
    3. return {"findings": [...]}  (LangGraph merges the five lists)

`@step(...)` wraps every node: progress for the browser, a trace event, log lines, timing,
and error handling (a failing specialist is marked "skipped"; the scan still finishes).
"""
import json
import shutil
import time
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

import jobs
import report as report_text
from agents import llm
from agents.runner import AgentError, run_agent
from agents.state import RepoMap, SpecialistReport, VerifierReport, WriterReport
from agents.tools import check_evidence, make_tools
from agents.trace import Tracer
from checks import code_rules, db_rules, dependencies, quality, secrets
from checks.common import SEVERITIES, finding, list_files, list_shipped_files, mask, rel, sort_findings
from checks.fixes import compare, write_fix
from checks.intake import IntakeError, describe_stack, download_github, unzip_safely
from db import get_store
from logs import log, set_scan

RANK = {s: i for i, s in enumerate(SEVERITIES)}


# ---------- per-scan runtime (things that cannot live in the state: keys, budget, tracer) ----------

@dataclass
class Run:
    cfg: object = None                 # llm.AIConfig or None
    budget: llm.Budget = field(default_factory=llm.Budget)
    tracer: Tracer = None
    tools: list = field(default_factory=list)
    ai_error: str = ""                 # set when the AI cannot work for this scan (bad key, no quota, budget)


RUNS = {}
FATAL_STATUS = {401, 403, 404, 429}    # rejected key, no access, unknown model, quota used up (after retries)


def run_of(state):
    return RUNS[state["scan_id"]]


def ai_on(state):
    return bool(state.get("use_ai")) and not run_of(state).ai_error


def try_ai(state, agent, work):
    """Run the AI part of a step. If it fails, the step keeps its rule results.
    Errors that will hit every agent (bad key, quota) switch the rest of the scan to rules only."""
    try:
        return work(), ""
    except Exception as error:
        detail = str(error) if isinstance(error, (AgentError, llm.BudgetExceeded)) else llm.short_error(error)
        status = getattr(error, "status_code", None)
        if status in FATAL_STATUS or isinstance(error, llm.BudgetExceeded):
            run_of(state).ai_error = detail
            log("agent").warning("AI turned off for the rest of this scan: %s", detail)
        else:
            log("agent").warning("%s AI part failed: %s", agent, detail)
        run_of(state).tracer.note(agent, f"AI part failed: {detail}")
        return None, f"AI part failed ({detail}); rule results kept."


def ai_off_reason(state):
    return run_of(state).ai_error or "AI is off"


# ---------- the step wrapper ----------

def step(name, critical=False):
    def wrap(fn):
        def node(state, config=None):
            scan_id = state["scan_id"]
            set_scan(scan_id)
            tracer = run_of(state).tracer
            jobs.step_update(scan_id, name, "running")
            event = tracer.add(name, "step", f"{jobs.STEP_LABELS.get(name, name)} started", status="running")
            log("scan").info("%s start", name)
            started = time.time()
            try:
                update, note = fn(state, config or {})
                status = "done"
            except (IntakeError, jobs.StepFailed) as error:
                jobs.step_update(scan_id, name, "failed", str(error), (time.time() - started) * 1000)
                tracer.finish(event, status="failed", output=str(error), ms=int((time.time() - started) * 1000))
                raise jobs.StepFailed(str(error)) from None
            except Exception as error:
                if critical:
                    raise
                detail = llm.short_error(error) if not isinstance(error, (AgentError, llm.BudgetExceeded)) else str(error)
                log("scan").warning("%s skipped: %s\n%s", name, detail, traceback.format_exc(limit=3))
                update, note, status = {}, f"Skipped: {detail}", "skipped"
            ms = (time.time() - started) * 1000
            jobs.step_update(scan_id, name, status, note, ms)
            tracer.finish(event, status=status, output=note, ms=int(ms),
                          name=f"{jobs.STEP_LABELS.get(name, name)} {status}")
            log("scan").info("%s %s in %dms: %s", name, status, ms, note)
            update = dict(update)
            update["agents"] = [{"name": name, "label": jobs.STEP_LABELS.get(name, name), "status": status,
                                 "note": note, "ms": int(ms),
                                 "findings": len(update.get("findings", []))}]
            return update
        node.__name__ = name
        return node
    return wrap


# ---------- 1. intake ----------

@step("intake", critical=True)
def intake(state, config):
    source, work = state["source"], Path(state["work_dir"])
    sub = None
    if source["kind"] == "github":
        zip_path = work / "repo.zip"
        label, sub = download_github(source["url"], zip_path)
    else:
        zip_path, label = Path(source["zip_path"]), source.get("label", "uploaded zip")
        if not zip_path.is_file():
            raise IntakeError("Upload not found. Please upload the zip again.")
    (work / "code").mkdir(exist_ok=True)
    root, stats = unzip_safely(zip_path, work / "code")
    if sub:
        candidate = (root / sub).resolve()
        if candidate.is_dir() and candidate.is_relative_to(root.resolve()):
            root = candidate
    files = list_files(root)
    if not files:
        raise IntakeError("We found no source files to check in this code.")
    stack = describe_stack(root, files)
    run_of(state).tools = make_tools(root)
    skipped = sum(v for k, v in stats.items() if k != "extracted")
    note = (f"{stack['files_scanned']} files · {', '.join(stack['languages'][:3]) or 'unknown language'}"
            f" · {', '.join(stack['frameworks'][:4]) or 'no framework found'}"
            + (f" · {skipped} files skipped while unzipping" if skipped else ""))
    run_of(state).tracer.note("intake", "Stack found by rules", input=stack)
    return {"root": str(root), "stack": stack, "intake_stats": stats, "source": {**source, "label": label}}, note


# ---------- 2. scout ----------

FOCUS_HINTS = {
    "focus_secrets": r"(\.env|config|settings|secret|client|supabase|firebase|docker|\.ya?ml$|\.toml$)",
    "focus_access_control": r"(\.sql$|\.rules$|rules\.json$|schema|model|prisma|policy|migration|db|repository|dao)",
    "focus_app_security": r"(route|api/|controller|handler|middleware|auth|webhook|upload|server|functions/|views?\.py|main\.py|app\.py|index\.(js|ts))",
    "focus_quality": r"\.(py|ts|tsx|js|jsx)$",
}


def rule_focus(root, files):
    """Without AI: pick focus files by name, biggest first."""
    import re
    rels = sorted(((rel(root, p), p.stat().st_size) for p in files), key=lambda x: -x[1])
    return {key: [{"path": r, "reason": "matched by file name"} for r, _ in rels if re.search(rx, r, re.I)][:15]
            for key, rx in FOCUS_HINTS.items()}


def file_tree(root, limit=400):
    paths = [rel(root, p) for p in list_files(root)]
    return "\n".join(paths[:limit]) + (f"\n... and {len(paths) - limit} more files" if len(paths) > limit else "")


@step("scout")
def scout(state, config):
    root = Path(state["root"])
    files = list_files(root)
    base = {"summary": "", "entry_points": [], "data_stores": [], "auth": "", **rule_focus(root, files)}
    if not ai_on(state):
        return {"repo_map": base}, f"Rules only: focus files picked by file name ({ai_off_reason(state)})."
    manifest_files = [p for p in files if p.name in ("package.json", "requirements.txt", "pyproject.toml")][:6]
    manifests = "\n\n".join(f"--- {rel(root, p)} ---\n{mask(p.read_text(encoding='utf-8', errors='ignore')[:2500])}"
                            for p in manifest_files)
    task = (f"Facts found by rules:\n{json.dumps(state['stack'], indent=1)}\n\n"
            f"File tree:\n{file_tree(root)}\n\nManifests:\n{manifests}\n\n"
            "Map this repository. Read a few key files (entry points, auth, database access) before you submit.")
    result, error = try_ai(state, "scout", lambda: run_agent("scout", task, RepoMap, ctx(state), run_of(state).tools,
                                                              max_steps=6, parent=config))
    if result is None:
        return {"repo_map": base}, f"Focus files picked by file name. {error}"
    repo_map = result.model_dump()
    for key in FOCUS_HINTS:                      # keep only real paths; fill gaps with the rule picks
        real = [f for f in repo_map[key] if (root / f["path"]).is_file()]
        repo_map[key] = (real + [f for f in base[key] if f["path"] not in {x["path"] for x in real}])[:15]
    return {"repo_map": repo_map}, repo_map["summary"][:280] or "Repository mapped."


# ---------- 3. specialists ----------

def ctx(state):
    r = run_of(state)
    return {"cfg": r.cfg, "budget": r.budget, "scan_id": state["scan_id"]}


def brief(f):
    return {"id": f["id"], "severity": f["severity"], "title": f["title"], "file": f["file"],
            "line": f["line_start"], "evidence": f["evidence"][:300], "confidence": f["confidence"]}


def specialist(state, config, agent, rule_findings, focus_key, extra="", max_steps=8, may_drop_rules=False,
               max_severity=None):
    """Rule findings + (optionally) the agent's review and new findings. Returns (findings, dropped, note)."""
    if not ai_on(state):
        return rule_findings, [], f"Rules only: {len(rule_findings)} findings ({ai_off_reason(state)})."
    repo_map = state.get("repo_map") or {}
    focus = "\n".join(f"- {f['path']}: {f['reason']}" for f in repo_map.get(focus_key, [])) or "(none picked; explore)"
    task = (f"App summary: {repo_map.get('summary') or 'unknown'}\n"
            f"Stack: {json.dumps({k: state['stack'].get(k) for k in ('languages', 'frameworks', 'backend', 'parts')})}\n"
            f"Entry points: {', '.join(repo_map.get('entry_points', [])[:15]) or 'unknown'}\n"
            f"Auth: {repo_map.get('auth') or 'unknown'}\n\n"
            f"Files to start with:\n{focus}\n\n"
            f"Rule findings for your area ({len(rule_findings)}), review each one:\n"
            f"{json.dumps([brief(f) for f in rule_findings[:40]], indent=1) if rule_findings else '[] (none)'}\n"
            f"{extra}\nInvestigate, then submit.")
    result, error = try_ai(state, agent, lambda: run_agent(agent, task, SpecialistReport, ctx(state), run_of(state).tools,
                                                            max_steps=max_steps, parent=config))
    if result is None:
        return rule_findings, [], f"{len(rule_findings)} rule findings. {error}"
    tracer = run_of(state).tracer
    by_id = {f["id"]: f for f in rule_findings}
    dropped = []
    for review in result.reviews:
        f = by_id.get(review.id)
        if not f:
            continue
        if review.action == "drop" and (may_drop_rules or f["confidence"] != "high"):
            dropped.append({**f, "dropped_by": agent, "reason": review.reason})
            by_id.pop(review.id)
            tracer.note(agent, f"dropped rule finding {f['id']}: {review.reason}")
            continue
        if review.action == "lower" and review.severity and RANK[review.severity] > RANK[f["severity"]]:
            tracer.note(agent, f"lowered {f['id']} {f['severity']} -> {review.severity}: {review.reason}")
            f["severity"] = review.severity
        f["review"] = review.reason
    new = []
    for a in result.findings:
        sev = a.severity
        if max_severity and RANK[sev] < RANK[max_severity]:
            sev = max_severity
        new.append(finding(f"ai:{agent}:{a.file}:{a.line_start}", report_text.CHECK_LABELS[agent], sev, a.title,
                           a.why, a.fix, agent=agent, file=a.file.strip("/"), line=a.line_start, line_end=a.line_end,
                           evidence=mask(a.evidence)[:1200], source="ai", confidence="medium"))
    kept = list(by_id.values()) + new
    note = (f"{len(kept)} findings ({len(new)} new from AI, {len(dropped)} rule findings dropped). "
            f"{result.notes}")[:300]
    return kept, dropped, note


def files_and_stack(state):
    root = Path(state["root"])
    return root, list_files(root), state["stack"]


@step("secrets")
def secrets_agent(state, config):
    root, files, stack = files_and_stack(state)
    rules = secrets.scan(root, files, list_shipped_files(root), stack, state["source"]["kind"])
    found, dropped, note = specialist(state, config, "secrets", rules, "focus_secrets", may_drop_rules=True, max_steps=7)
    return {"findings": found, "dropped": dropped}, note


@step("access_control")
def access_agent(state, config):
    root, files, _ = files_and_stack(state)
    found, dropped, note = specialist(state, config, "access_control", db_rules.scan(root, files),
                                      "focus_access_control", max_steps=9)
    return {"findings": found, "dropped": dropped}, note


@step("app_security")
def appsec_agent(state, config):
    root, files, stack = files_and_stack(state)
    found, dropped, note = specialist(state, config, "app_security", code_rules.scan(root, files, stack),
                                      "focus_app_security", max_steps=10)
    return {"findings": found, "dropped": dropped}, note


@step("dependencies")
def dependencies_agent(state, config):
    root, files, _ = files_and_stack(state)
    metrics, found = dependencies.scan(root, files)
    note = metrics["error"] or (f"{metrics['packages']} packages checked against OSV.dev, "
                                f"{metrics['vulnerable']} with known issues.")
    return {"findings": found, "dependencies": metrics}, note


@step("quality")
def quality_agent(state, config):
    root, files, _ = files_and_stack(state)
    metrics, rules = quality.scan(root, files)
    facts = (f"\nMeasured numbers:\n{json.dumps({k: v for k, v in metrics.items()}, indent=1, default=str)[:6000]}\n")
    found, dropped, note = specialist(state, config, "quality", rules, "focus_quality", extra=facts, max_steps=5,
                                      may_drop_rules=True, max_severity="medium")
    head = (f"{metrics['code_lines']} code lines · {metrics['duplication_percent']}% duplicated · "
            f"{metrics['test_files']} test files"
            + (f" · coverage {metrics['coverage']['percent']}%" if metrics.get("coverage") else " · no coverage report"))
    return {"findings": found, "dropped": dropped, "quality": metrics}, head + ". " + note


# ---------- 4. verifier ----------

def dedupe(findings):
    """Same id, or an AI finding on the same file/line as a rule finding of the same agent -> keep one."""
    seen, out = {}, []
    for f in sorted(findings, key=lambda f: (f["source"] != "rule", RANK[f["severity"]])):
        near = next((g for g in out if f["source"] == "ai" and g["file"] == f["file"] and g["agent"] == f["agent"]
                     and g["line_start"] and f["line_start"] and abs(g["line_start"] - f["line_start"]) <= 2), None)
        if f["id"] in seen or near:
            continue
        seen[f["id"]] = f
        out.append(f)
    return out


@step("verifier")
def verifier(state, config):
    root = Path(state["root"])
    tracer = run_of(state).tracer
    findings, dropped = dedupe([dict(f) for f in state.get("findings", [])]), []
    # (a) rule: an AI finding must quote code that really exists in that file
    checked = []
    for f in findings:
        if f["source"] == "ai":
            ok, line = check_evidence(root, f)
            if not ok:
                dropped.append({**f, "dropped_by": "verifier", "reason": "The quoted code was not found in the file."})
                tracer.note("verifier", f"dropped {f['id']}: quoted code not found in {f['file']}")
                continue
            if line and line != f["line_start"]:
                f["line_end"] = line + (f["line_end"] - f["line_start"])
                f["line_start"] = line
            f["where"] = f"{f['file']}:{f['line_start']}"
        checked.append(f)
    findings = checked
    doubtful = [f for f in findings if f["confidence"] != "high" and f["agent"] != "quality"]
    if not ai_on(state) or not doubtful:
        note = f"{len(findings)} findings kept, {len(dropped)} dropped by the evidence check."
        return {"verified": sort_findings(findings), "dropped": dropped}, note
    # (b) AI skeptic: try to disprove the findings that are not certain
    verdicts, error = {}, ""
    for i in range(0, min(len(doubtful), 36), 12):
        batch = doubtful[i:i + 12]
        task = ("Findings to verify:\n" + json.dumps([{**brief(f), "why": f["why"][:200], "agent": f["agent"]}
                                                      for f in batch], indent=1) + "\n\nVerify each one, then submit.")
        result, error = try_ai(state, "verifier", lambda: run_agent("verifier", task, VerifierReport, ctx(state),
                                                                     run_of(state).tools, max_steps=8, parent=config))
        if result is None:
            break
        verdicts.update({v.id: v for v in result.verdicts})
    kept = []
    for f in findings:
        v = verdicts.get(f["id"])
        if v and v.action == "drop":
            dropped.append({**f, "dropped_by": "verifier", "reason": v.reason})
            tracer.note("verifier", f"dropped {f['id']}: {v.reason}")
            continue
        if v:
            if v.action == "lower" and v.severity and RANK[v.severity] > RANK[f["severity"]]:
                f["severity"] = v.severity
            f["confidence"] = v.confidence
            f["verifier"] = v.reason
        kept.append(f)
    note = (f"{len(kept)} findings kept, {len(dropped)} dropped "
            f"({len(verdicts)} checked by the skeptic agent). {error}").strip()
    return {"verified": sort_findings(kept), "dropped": dropped}, note


# ---------- 5. fix + report ----------

@step("report")
def report_step(state, config):
    root = Path(state["root"])
    findings = state.get("verified", [])
    result = {"retested": False, "fix_file": None, "fix_sql": ""}
    if state.get("mode", "fix") == "fix":
        fix = write_fix(root)
        if fix:
            from checks import run_rules
            after = {f["id"] for f in run_rules(root, state["source"]["kind"])["findings"]}
            compare(findings, after)
            result.update(retested=True, fix_file=fix.name, fix_sql=fix.read_text(encoding="utf-8"))
    headline = report_text.headline(findings, result["retested"])
    actions = report_text.actions(findings, result["fix_file"])
    note_ai = ""
    if ai_on(state) and findings:
        try:
            items = [{"id": f["id"], "severity": f["severity"], "title": f["title"], "why": f["why"][:300]}
                     for f in findings[:40]]
            w = run_agent("writer", "Findings:\n" + json.dumps(items, indent=1), WriterReport, ctx(state), [],
                          max_steps=1, parent=config)
            plain = {i.id: i.plain for i in w.items}
            for f in findings:
                if plain.get(f["id"]):
                    f["plain"] = plain[f["id"]]
            if w.headline:
                headline = w.headline + " " + (f"({report_text.count_text(findings)})" if findings else "")
            if w.actions:
                actions = w.actions[:3]
        except Exception as error:
            note_ai = f" Plain-English summary skipped: {llm.short_error(error)}."
    run = run_of(state)
    stack = state["stack"]
    result.update({
        "name": state.get("name") or "Untitled check", "date": date.today().isoformat(),
        "intake": {"app_folder": state["source"]["label"], "platform": stack["platform"], "backend": stack["backend"],
                   "files_scanned": stack["files_scanned"], "languages": stack["languages"],
                   "frameworks": stack["frameworks"], "parts": stack["parts"]},
        "summary": (state.get("repo_map") or {}).get("summary", ""),
        "findings": findings, "dropped": state.get("dropped", []), "headline": headline, "actions": actions,
        "quality": state.get("quality") or {}, "dependencies": state.get("dependencies") or {},
        "agents": state.get("agents", []),
        "ai": {"used": bool(state.get("use_ai")) and not run.ai_error,
               "model": run.cfg.label if run.cfg and state.get("use_ai") else "", "error": run.ai_error,
               **run.budget.summary()},
        "ai_note": (f"AI agents stopped early ({run.ai_error}); the rule checks still ran in full." if run.ai_error
                    else f"AI agents used {run.cfg.label}." if state.get("use_ai") else state.get("ai_reason", ""))
                   + note_ai,
    })
    doc = {"id": uuid.uuid4().hex, "user_id": state["user_id"], "scan_id": state["scan_id"], "name": result["name"],
           "created": datetime.now(timezone.utc).isoformat(), "headline": headline,
           "counts": {s: sum(f["severity"] == s for f in findings) for s in SEVERITIES}, "result": result}
    get_store().insert("reports", doc)
    return {"result": {**result, "report_id": doc["id"]}}, f"Report saved: {report_text.count_text(findings) or 'no findings'}."
