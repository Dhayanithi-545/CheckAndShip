"""Check&Ship entry point: command line + a small local web server for the dashboard.

  python main.py check <code-folder>            static checks + report
  python main.py fix <code-folder> [--apply]    write fix, re-test on a copy, report
  python main.py live <scope.json> [--folder X] two-user test on staging (needs signed scope)
  python main.py serve                          dashboard at http://127.0.0.1:8000
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import ai
import audit
import live_test
import report

APP_DIR = Path(__file__).resolve().parent.parent
FRONTEND = APP_DIR / "frontend"


def load_env():
    """Read KEY=value lines from app/.env or the repo's .env (real environment variables win)."""
    for path in (APP_DIR / ".env", APP_DIR.parent / ".env"):
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip().strip('"'))


def safe_name(name, folder):
    return re.sub(r"[^\w-]", "-", name or Path(folder).resolve().name)[:60]


# ---------- the three jobs (used by both the CLI and the web API) ----------

def do_check(folder, name=None, consent="none"):
    result = audit.run_static(folder)
    result["name"] = safe_name(name, folder)
    ai.explain(result["findings"], consent)
    result["report_folder"] = str(report.save(result))
    return result


def do_fix(folder, name=None, apply=False):
    """Fix on a COPY of the code, re-test the copy, and report. --apply also commits the fix to a new git branch."""
    name = safe_name(name, folder)
    before = audit.run_static(folder)
    copy = report.REPORTS_DIR / name / "fixed-code"
    shutil.rmtree(copy, ignore_errors=True)
    shutil.copytree(folder, copy, ignore=shutil.ignore_patterns(*audit.SKIP_DIRS))
    fix_file = audit.write_fix(copy)
    result = audit.compare(before, audit.run_static(copy))
    result.update(name=name, retested=True, fix_file=str(fix_file) if fix_file else None)
    if apply and fix_file:
        result["git"] = commit_fix(Path(folder), fix_file)
    result["report_folder"] = str(report.save(result))
    return result


def commit_fix(repo, fix_file):
    """Put the fix migration on a new branch 'checkandship-fixes' in the client's repo (local only, no push)."""
    if not (repo / ".git").exists():
        return "Not a git repo: copy the fix file in by hand."
    target = repo / "supabase" / "migrations" / fix_file.name
    target.parent.mkdir(parents=True, exist_ok=True)
    run = lambda *args: subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if run("checkout", "-b", "checkandship-fixes").returncode != 0:
        return "Could not create branch 'checkandship-fixes' (does it already exist?)."
    shutil.copy(fix_file, target)
    run("add", str(target))
    done = run("commit", "-m", "Fix database access rules (Check&Ship)")
    return "Committed on branch 'checkandship-fixes'. Push it and open a pull request." if done.returncode == 0 else done.stderr


def do_live(scope, folder=None, name=None, consent="none"):
    live = live_test.run_two_user_test(scope)
    result = audit.run_static(folder) if folder else {"intake": {"platform": "unknown", "backend": "Supabase"}, "findings": []}
    result["findings"] = live["findings"] + result["findings"]
    result.update(name=safe_name(name or live["client"], folder or "live"), live=live)
    ai.explain(result["findings"], consent)
    result["report_folder"] = str(report.save(result))
    return result


# ---------- web server ----------

class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else (json.dumps(body) if ctype == "application/json" else body).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        pages = {"/": "index.html", "/landing": "landing.html"}
        if self.path in pages:
            return self.send(200, (FRONTEND / pages[self.path]).read_bytes(), "text/html")
        if self.path == "/api/reports":
            names = sorted(p.name for p in report.REPORTS_DIR.glob("*") if p.is_dir()) if report.REPORTS_DIR.exists() else []
            return self.send(200, names)
        if m := re.fullmatch(r"/reports/([\w-]+)/(report\.html|report\.md|video-script\.md|result\.json)", self.path):
            path = report.REPORTS_DIR / m.group(1) / m.group(2)
            if path.is_file():
                return self.send(200, path.read_bytes(), "text/html" if path.suffix == ".html" else "text/plain")
        self.send(404, {"error": "not found"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        for key in ("folder", "scope"):   # relative paths are relative to the repo root
            if body.get(key) and not Path(body[key]).is_absolute():
                body[key] = str(APP_DIR.parent / body[key])
        jobs = {"/api/check": lambda: do_check(body["folder"], body.get("name"), body.get("ai", "none")),
                "/api/fix": lambda: do_fix(body["folder"], body.get("name")),
                "/api/live": lambda: do_live(body["scope"], body.get("folder") or None, body.get("name"), body.get("ai", "none"))}
        if self.path not in jobs:
            return self.send(404, {"error": "not found"})
        try:
            result = jobs[self.path]()
            result["markdown"] = report.to_markdown(result)
            self.send(200, result)
        except (PermissionError, FileNotFoundError, RuntimeError, KeyError, ValueError) as error:
            self.send(400, {"error": str(error)})


def serve(port):
    # 127.0.0.1 only: the dashboard reads folders on this computer, so it must not be reachable from the network.
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Check&Ship dashboard: http://127.0.0.1:{port}   (Ctrl+C to stop)")
    server.serve_forever()


# ---------- command line ----------

def print_summary(result):
    print(report.headline(result["findings"], result.get("retested", False)))
    for f in result["findings"]:
        status = f"  [{f['status']}]" if result.get("retested") else ""
        print(f"  {f['severity'].upper():9}{f['title']}{status}")
    if result.get("git"):
        print("Git:", result["git"])
    print("Report:", result["report_folder"])


def main():
    load_env()
    parser = argparse.ArgumentParser(description="Check&Ship launch safety check")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check", help="static checks + report")
    p.add_argument("folder"); p.add_argument("--name"); p.add_argument("--ai", default="none", choices=["none", "no-training", "any"])
    p = sub.add_parser("fix", help="write fix, re-test on a copy, report")
    p.add_argument("folder"); p.add_argument("--name"); p.add_argument("--apply", action="store_true", help="commit fix to a new git branch")
    p = sub.add_parser("live", help="two-user test on staging (needs signed scope file)")
    p.add_argument("scope"); p.add_argument("--folder"); p.add_argument("--name"); p.add_argument("--ai", default="none", choices=["none", "no-training", "any"])
    p = sub.add_parser("serve", help="open the dashboard")
    p.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        if args.command == "check":
            print_summary(do_check(args.folder, args.name, args.ai))
        elif args.command == "fix":
            print_summary(do_fix(args.folder, args.name, args.apply))
        elif args.command == "live":
            print_summary(do_live(args.scope, args.folder, args.name, args.ai))
        else:
            serve(args.port)
    except (PermissionError, FileNotFoundError, RuntimeError) as error:
        sys.exit(f"Stopped: {error}")


if __name__ == "__main__":
    main()
