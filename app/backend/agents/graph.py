"""The agent team, wired together with LangGraph. Start reading here.

                       +--> secrets --------+
                       +--> access_control -+
    intake --> scout --+--> app_security ---+--> verifier --> report
                       +--> dependencies ---+
                       +--> quality --------+

- intake        get the code (zip / GitHub), unzip safely, find the stack            (rules)
- scout         map the repo: what it does, entry points, focus files per specialist (AI, rules fallback)
- 5 specialists run in parallel; each = rule check + AI agent that reviews and digs deeper
- verifier      evidence check (rules) + skeptic agent that tries to disprove findings
- report        write fixes we can prove safe, re-test, plain-English summary, save

`run_scan(scan, params)` is what a background job calls. It decides if AI may be used,
creates the per-scan tracer and budget, runs the graph and always deletes the code afterwards.
"""
import shutil
import tempfile
from pathlib import Path

from langgraph.graph import END, START, StateGraph

from agents import llm, nodes
from agents.state import ScanState
from agents.trace import Tracer, flush_langfuse, langfuse_handler
from config import DATA_DIR
from logs import log

SPECIALISTS = {"secrets": nodes.secrets_agent, "access_control": nodes.access_agent,
               "app_security": nodes.appsec_agent, "dependencies": nodes.dependencies_agent,
               "quality": nodes.quality_agent}


def build_graph():
    g = StateGraph(ScanState)
    g.add_node("intake", nodes.intake)
    g.add_node("scout", nodes.scout)
    for name, fn in SPECIALISTS.items():
        g.add_node(name, fn)
    g.add_node("verifier", nodes.verifier)
    g.add_node("report", nodes.report_step)
    g.add_edge(START, "intake")
    g.add_edge("intake", "scout")
    for name in SPECIALISTS:
        g.add_edge("scout", name)                     # fan out: all five start together
    g.add_edge(list(SPECIALISTS), "verifier")         # fan in: the verifier waits for all five
    g.add_edge("verifier", "report")
    g.add_edge("report", END)
    return g.compile(name="checkandship-scan")


GRAPH = build_graph()


def decide_ai(params):
    """AI may read code only with the user's consent, and (for providers that may train on data) a second one."""
    cfg, reason = llm.resolve(params.get("ai"))
    if not cfg:
        return None, reason
    if not params.get("consent"):
        return cfg, "AI agents were not used: you did not allow AI to read the code for this check (rules only)."
    if cfg.may_train and not params.get("consent_training"):
        return cfg, (f"AI agents were not used: {cfg.label} may train on what it receives, and you did not "
                     "accept that for this check (rules only).")
    return cfg, ""


def run_scan(scan, params):
    """Run the whole team on one scan. Returns the report id. Raises jobs.StepFailed for user-facing problems."""
    cfg, reason = decide_ai(params)
    use_ai = bool(cfg) and not reason
    tracer = Tracer(scan["id"])
    callbacks = [tracer] + ([h] if (h := langfuse_handler()) else [])
    nodes.RUNS[scan["id"]] = nodes.Run(cfg=cfg if use_ai else None, tracer=tracer)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=DATA_DIR, prefix="scan-"))
    tracer.note("scan", f"AI: {cfg.label}" if use_ai else f"AI off: {reason}")
    log("scan").info("AI %s", f"on: {cfg.label}" if use_ai else f"off: {reason}")
    source = params["source"]
    try:
        state = GRAPH.invoke(
            {"scan_id": scan["id"], "user_id": scan["user_id"], "name": params.get("name"), "mode": params.get("mode", "fix"),
             "source": source, "work_dir": str(work), "use_ai": use_ai, "ai_reason": reason,
             "findings": [], "dropped": [], "agents": []},
            config={"callbacks": callbacks, "recursion_limit": 30, "max_concurrency": 2 if (cfg and cfg.shared) else 5,
                    "run_name": f"scan {scan['id'][:8]}", "metadata": {"scan_id": scan["id"]}})
        return state["result"]["report_id"]
    finally:
        shutil.rmtree(work, ignore_errors=True)                       # we never keep users' code
        if source.get("zip_path"):
            Path(source["zip_path"]).unlink(missing_ok=True)
        nodes.RUNS.pop(scan["id"], None)
        if len(callbacks) > 1:
            flush_langfuse()
