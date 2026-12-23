"""Turn scan results into a report a non-technical founder reads in two minutes.

Writes report.md, report.html (prints cleanly to PDF) and video-script.md (rendered on request
by the API; the command-line tool also saves them to app/reports/<name>/).
Wording rules: calm, no "breach"/"leak", never "your app is secure", every claim backed by a check.
"""
import html
import json
from collections import Counter
from datetime import date
from pathlib import Path

from checks.common import SEVERITIES
from config import APP_DIR

REPORTS_DIR = APP_DIR / "reports"
CHECK_LABELS = {"secrets": "secret scan", "access_control": "rule review", "app_security": "code review",
                "dependencies": "dependencies", "quality": "code quality", "two-user": "two-user test"}
AGENT_RAN = {
    "secrets": "Secrets: keys, passwords and settings files in the code and in the built website",
    "access_control": "Access control: database rules (Supabase RLS, Firebase rules) and code that reads user data",
    "app_security": "App security: login checks, injection, webhooks, AI endpoints and other server code paths",
    "dependencies": "Dependencies: installed packages checked against the OSV.dev database of known issues",
    "quality": "Code quality: duplicated code, very complex functions, tests and coverage",
    "verifier": "Verification: every AI finding must quote real code; a skeptic agent re-checked uncertain ones",
}


def count_text(findings):
    counts = Counter(f["severity"] for f in findings)
    return ", ".join(f"{counts[s]} {s}" for s in SEVERITIES if counts[s])


def headline(findings, retested):
    if not findings:
        return "We found no issues in the checks we ran. That is not a guarantee; see Limits."
    text = f"We found {count_text(findings)} issue{'s' if len(findings) > 1 else ''}."
    if retested:
        fixed = sum(f["status"] == "fixed" for f in findings)
        text += f" After the fixes, {fixed} of {len(findings)} passed the re-test."
    return text


def actions(findings, fix_file):
    open_ = [f for f in findings if f["status"] == "open"]
    checks = {f["check"] for f in open_ if f["severity"] in ("critical", "high")}
    todo = []
    if "secret scan" in checks:
        todo.append("Rotate the exposed keys today (make new ones, delete the old ones), then keep them only in server settings.")
    if fix_file:
        todo.append(f"Review and apply the database fix `{Path(fix_file).name}` on staging, then on production.")
    elif checks & {"rule review", "two-user test"}:
        todo.append("Fix the database rules listed below so each user can reach only their own data.")
    if "code review" in checks:
        todo.append("Add login checks and limits to the server endpoints listed below.")
    if "dependencies" in checks:
        todo.append("Upgrade the packages with known security issues.")
    return todo[:3] or ["Keep the checks running after each big change (re-run this check before launch)."]


def tested_lines(result):
    agents = {a["name"]: a for a in result.get("agents", [])}
    ran = [AGENT_RAN[n] + ("" if agents[n]["status"] == "done" else f" (skipped: {agents[n]['note']})")
           for n in AGENT_RAN if n in agents]
    if not agents:   # older reports and command-line runs
        ran = ["Secret scan of the code", "Database rule review (Supabase RLS policies / Firebase rules)",
               "Server code review (AI endpoints, payment webhooks)"]
    not_ran = ["Production was not touched. We read the code; we did not run it.",
               "Adding or deleting rows as another user was not tried, because it would change data."]
    if result.get("live"):
        ran.append(f"Two-user test on the staging project ({len(result['live']['requests'])} requests, all logged)")
        if not result["intake"].get("files_scanned"):
            ran = ran[-1:]
            not_ran.insert(0, "The code was not checked in this report (run a code check too).")
    else:
        not_ran.insert(0, "The two-user test was not run (it needs a staging project and an ownership check).")
    if result.get("ai_note"):
        ran.append(result["ai_note"])
    return ran, not_ran


def proof(f):
    if f.get("proof"):
        return f["proof"]
    where = f.get("where") or f.get("file") or ""
    ev = f" — `{f['evidence'][:160]}`" if f.get("evidence") else ""
    return f"Found by the {f['check']} in `{where}`{ev}."


def retest_text(f, retested):
    if not retested or f.get("source") == "ai":
        return "Not re-tested yet"
    if f["status"] == "open":
        return "Still open"
    return "Passed" if f["check"] == "two-user test" else "Passed the code re-check (confirm with the two-user test on staging)"


def quality_lines(result):
    q, d = result.get("quality") or {}, result.get("dependencies") or {}
    lines = []
    if q:
        cov = f"{q['coverage']['percent']}% (from {q['coverage']['file']})" if q.get("coverage") else "no coverage report found"
        lines += [f"Code lines: {q.get('code_lines', 0)} in {q.get('code_files', 0)} files",
                  f"Duplicated: {q.get('duplication_percent', 0)}% ({len(q.get('duplicate_blocks', []))} repeated blocks)",
                  f"Average complexity per function: {q.get('avg_complexity', 0)}; very complex functions: "
                  f"{len(q.get('complex_functions', []))}",
                  f"Test files: {q.get('test_files', 0)}; coverage: {cov}"]
    if d:
        lines.append(d.get("error") or f"Packages: {d.get('packages', 0)} checked, {d.get('vulnerable', 0)} with known issues")
    return lines


def to_markdown(result):
    i, findings, retested = result["intake"], result["findings"], result.get("retested", False)
    ran, not_ran = tested_lines(result)
    md = [f"# Launch Safety Check: {result['name']}", "",
          f"**Date:** {result['date']} | **Code:** {i.get('app_folder', '')} | "
          f"**Platform:** {i['platform']} | **Backend:** {i['backend']}", "",
          "## Headline", result.get("headline") or headline(findings, retested), ""]
    if result.get("summary"):
        md += ["## About the app", result["summary"], ""]
    md += ["## Your 3 actions"] + [f"{n}. {a}" for n, a in
                                   enumerate(result.get("actions") or actions(findings, result.get("fix_file")), 1)]
    md += ["", "## What we tested"] + [f"- {x}" for x in ran] + ["", "**Not tested:**"] + [f"- {x}" for x in not_ran]
    if q := quality_lines(result):
        md += ["", "## Code health"] + [f"- {x}" for x in q]
    md += ["", "## Findings"]
    for n, f in enumerate(findings, 1):
        md += [f"### {n}. {f['title']} — {f['severity'].capitalize()}",
               f"- **Why it matters:** {f.get('plain') or f['why']}",
               f"- **Proof:** {proof(f)}",
               f"- **Fix:** {f['fix']}",
               f"- **Confidence:** {f.get('confidence', 'high')}",
               f"- **Re-test:** {retest_text(f, retested)}", ""]
    fixed = [f for f in findings if f["status"] == "fixed"]
    if fixed:
        md += ["## What we fixed", "| Change | Finding | Re-test |", "|---|---|---|"]
        md += [f"| {f['fix']} | {f['title']} | Passed |" for f in fixed]
        md.append("")
    md += ["## Limits",
           f"This check covers the tests listed above on {result['date']}. It is not a guarantee that the app is secure."]
    return "\n".join(md) + "\n"


def to_html(result):
    e = html.escape
    findings, retested = result["findings"], result.get("retested", False)
    ran, not_ran = tested_lines(result)
    cards = "".join(
        f"<div class='f {e(f['severity'])}'><b>{n}. {e(f['title'])}</b> <span class='tag'>{e(f['severity'])}</span>"
        f"<p><b>Why it matters:</b> {e(f.get('plain') or f['why'])}</p><p><b>Proof:</b> {e(proof(f))}</p>"
        f"<p><b>Fix:</b> {e(f['fix'])}</p><p><b>Re-test:</b> {e(retest_text(f, retested))}</p></div>"
        for n, f in enumerate(findings, 1))
    li = lambda items: "".join(f"<li>{e(x)}</li>" for x in items)
    health = quality_lines(result)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Launch Safety Check: {e(result['name'])}</title>
<style>body{{font:16px/1.55 system-ui,sans-serif;max-width:760px;margin:24px auto;padding:0 16px;color:#1c1c1c;background:#fff}}
h1{{font-size:26px}}.head{{font-size:19px;padding:14px;background:#f6f1ee;border-left:4px solid #d9481c;border-radius:6px}}
.f{{border-left:5px solid #999;padding:6px 14px;margin:14px 0;background:#fafafa}}.f p{{margin:4px 0}}
.critical{{border-color:#9b1c1c}}.high{{border-color:#ef6c00}}.medium{{border-color:#f9a825}}.low{{border-color:#2e7d32}}
.tag{{font-size:12px;text-transform:uppercase;padding:2px 6px;border-radius:4px;background:#eee}}
@media print{{.f{{break-inside:avoid}}}}</style></head><body>
<h1>Launch Safety Check: {e(result['name'])}</h1>
<p>Date: {e(result['date'])} · Platform: {e(result['intake']['platform'])} · Backend: {e(result['intake']['backend'])}</p>
<p class="head">{e(result.get('headline') or headline(findings, retested))}</p>
<h2>Your 3 actions</h2><ol>{li(result.get('actions') or actions(findings, result.get('fix_file')))}</ol>
<h2>What we tested</h2><ul>{li(ran)}</ul><p><b>Not tested:</b></p><ul>{li(not_ran)}</ul>
{f'<h2>Code health</h2><ul>{li(health)}</ul>' if health else ''}
<h2>Findings</h2>{cards or '<p>No findings in the checks we ran.</p>'}
<h2>Limits</h2><p>This check covers the tests listed above on {e(result['date'])}. It is not a guarantee that the app is secure.</p>
</body></html>"""


def video_script(result):
    findings = result["findings"]
    if not findings:
        return "# Video script\n\nNo findings: show the checks running and the clean result (about 1 minute).\n"
    fixed = [f for f in findings if f["status"] == "fixed"]
    worst = fixed[0] if result.get("retested") and fixed else findings[0]
    live = [f for f in findings if f["check"] == "two-user test"]
    steps = [
        f"**0:00 Hook (15s).** \"The biggest thing we found: {worst['title']}.\"",
        ("**0:15 Show it (60s).** On staging, log in as test user A and show the request that returned user B's data. "
         f"Proof: {live[0]['proof']}") if live else
        f"**0:15 Show it (60s).** Open `{worst.get('where') or worst.get('file')}` and point at the problem. "
        f"Explain why it matters: {worst['why']}",
        f"**1:15 The fix (45s).** Show the change: {worst['fix']}",
        "**2:00 Re-test (30s).** Run the same check again and show it now passes." if result.get("retested")
        else "**2:00 Re-test (30s).** After the fix is applied, run the check again and show it passes.",
        "**2:30 Your 3 actions (30s).** " + " ".join(f"({n}) {a}" for n, a in
                                                     enumerate(result.get("actions") or actions(findings, result.get('fix_file')), 1)),
        "Rules: test accounts and fake data only. Hide keys and emails on screen. Calm tone, no fear words.",
    ]
    return f"# Video script: {result['name']} (about 3 minutes)\n\n" + "\n\n".join(steps) + "\n"


def save(result):
    """Write all report files into app/reports/<name>/ and return that folder (command-line tool)."""
    result.setdefault("date", date.today().isoformat())
    folder = REPORTS_DIR / result["name"]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.md").write_text(to_markdown(result), encoding="utf-8")
    (folder / "report.html").write_text(to_html(result), encoding="utf-8")
    (folder / "video-script.md").write_text(video_script(result), encoding="utf-8")
    (folder / "result.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return folder
