"""Background jobs: a scan runs in a worker thread, the browser polls for progress.

Flow:
    POST /api/scans      -> create_scan() saves {status: "queued"} and returns at once (HTTP 202)
    worker thread        -> run() calls the agent pipeline; each step reports through step_update()
    GET /api/scans/<id>  -> the browser asks every 2 s and shows the steps

Progress is kept in memory while a scan runs (fast, no races between parallel agents) and
written to the database after every change, so it survives a page reload.
If the server restarts mid-scan, `recover()` marks those scans as failed with a clear reason.
"""
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from db import get_store
from logs import log, set_scan

WORKERS = 2                                   # scans that run at the same time (7 GB RAM machine)
STEPS = ["intake", "scout", "secrets", "access_control", "app_security", "dependencies", "quality",
         "verifier", "report"]
STEP_LABELS = {"intake": "Get the code", "scout": "Map the app", "secrets": "Secrets",
               "access_control": "Access control", "app_security": "App security", "dependencies": "Dependencies",
               "quality": "Code quality", "verifier": "Verify findings", "report": "Fix and report"}
_executor = ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="scan")
_live = {}                                    # scan_id -> scan document while it runs
_lock = threading.Lock()


def now():
    return datetime.now(timezone.utc).isoformat()


class StepFailed(Exception):
    """Raised by a step that cannot continue. The message is shown to the user."""


def create_scan(user_id, label, kind):
    scan = {"id": uuid.uuid4().hex, "user_id": user_id, "status": "queued", "created": now(), "source": label,
            "kind": kind, "steps": {s: {"label": STEP_LABELS[s], "status": "waiting", "note": "", "ms": 0}
                                    for s in STEPS},
            "error": "", "report_id": "", "started": "", "finished": ""}
    get_store().insert("scans", scan)
    return scan


def _save(scan_id):
    scan = _live.get(scan_id)
    if scan:
        get_store().update("scans", {"id": scan_id}, {k: scan[k] for k in ("status", "steps", "error", "report_id",
                                                                          "started", "finished")})


def update(scan_id, **changes):
    with _lock:
        if scan_id in _live:
            _live[scan_id].update(changes)
    _save(scan_id)


def step_update(scan_id, step, status, note="", ms=None):
    """status: waiting | running | done | skipped | failed"""
    with _lock:
        scan = _live.get(scan_id)
        if not scan:
            return
        entry = scan["steps"].setdefault(step, {"label": STEP_LABELS.get(step, step), "status": "", "note": "", "ms": 0})
        entry.update(status=status, note=note[:300] if note else entry["note"])
        if ms is not None:
            entry["ms"] = int(ms)
    _save(scan_id)


def get_scan(scan_id, user_id):
    with _lock:
        live = _live.get(scan_id)
        if live and live["user_id"] == user_id:
            return dict(live)
    return get_store().find_one("scans", {"id": scan_id, "user_id": user_id})


def submit(scan, work):
    """Run `work(scan)` in the background. `work` returns the report id."""
    with _lock:
        _live[scan["id"]] = scan

    def run():
        set_scan(scan["id"])
        started = time.time()
        update(scan["id"], status="running", started=now())
        log("scan").info("started source=%s", scan["source"])
        try:
            report_id = work(scan)
            update(scan["id"], status="done", report_id=report_id, finished=now())
            log("scan").info("done in %.1fs report=%s", time.time() - started, report_id[:8])
        except StepFailed as error:
            update(scan["id"], status="failed", error=str(error), finished=now())
            log("scan").warning("failed: %s", error)
        except Exception:                      # a bug: full details in the log, a calm message for the user
            log("scan").error("crashed:\n%s", traceback.format_exc())
            update(scan["id"], status="failed", finished=now(),
                   error="Something went wrong on our side while checking this code. The details are in the server log.")
        finally:
            with _lock:
                _live.pop(scan["id"], None)
            set_scan("-")

    _executor.submit(run)


def recover():
    """At start-up: scans left 'queued' or 'running' by a stopped server can never finish. Say so."""
    store = get_store()
    for status in ("queued", "running"):
        for scan in store.find("scans", {"status": status}, ["id"]):
            store.update("scans", {"id": scan["id"]}, {"status": "failed", "finished": now(),
                                                       "error": "The server restarted during this check. Please run it again."})
