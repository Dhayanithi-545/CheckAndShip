"""Check&Ship entry point.

  python app/backend/main.py serve [--host 0.0.0.0] [--port 8000]   run the SaaS (API + React app)
  python app/backend/main.py check <code-folder>                     owner tool: checks + report files
  python app/backend/main.py fix <code-folder> [--apply]             owner tool: fix on a copy, re-check
  python app/backend/main.py live <scope.json> [--folder X]          owner tool: two-user test (signed scope)
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import audit
import live_test
import report
import server

BACKEND_DIR = Path(__file__).resolve().parent
APP_DIR = BACKEND_DIR.parent


def load_env():
    """Read KEY=value lines from app/backend/.env (with legacy fallbacks); real env vars win."""
    for path in (BACKEND_DIR / ".env", APP_DIR / ".env", APP_DIR.parent / ".env"):
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip().strip('"'))


def safe_name(name, folder):
    return re.sub(r"[^\w-]", "-", name or Path(folder).resolve().name)[:60]


def do_check(folder, name=None):
    result = audit.run_static(folder)
    result["name"] = safe_name(name, folder)
    result["report_folder"] = str(report.save(result))
    return result


def do_fix(folder, name=None, apply=False):
    """Fix on a COPY of the code, re-check the copy, and report. --apply also commits the fix to a new git branch."""
    name = safe_name(name, folder)
    copy = report.REPORTS_DIR / name / "fixed-code"
    shutil.rmtree(copy, ignore_errors=True)
    shutil.copytree(folder, copy, ignore=shutil.ignore_patterns(*audit.SKIP_DIRS))
    result = audit.fix_and_recheck(copy)
    result["name"] = name
    if result["fix_file"]:
        result["fix_file"] = str(copy / "supabase" / "migrations" / result["fix_file"])
        if apply:
            result["git"] = commit_fix(Path(folder), Path(result["fix_file"]))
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


def do_live(scope_path, folder=None, name=None):
    scope = live_test.load_scope(scope_path)
    live = live_test.run_two_user_test(scope, live_test.credentials_from_env())
    result = audit.run_static(folder) if folder else {"intake": {"platform": "unknown", "backend": "Supabase"}, "findings": []}
    result["findings"] = live["findings"] + result["findings"]
    result.update(name=safe_name(name or live["client"], folder or "live"), live=live)
    result["report_folder"] = str(report.save(result))
    return result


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
    p = sub.add_parser("serve", help="run the web app")
    p.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    p = sub.add_parser("check", help="static checks + report")
    p.add_argument("folder"); p.add_argument("--name")
    p = sub.add_parser("fix", help="write fix, re-check on a copy, report")
    p.add_argument("folder"); p.add_argument("--name"); p.add_argument("--apply", action="store_true")
    p = sub.add_parser("live", help="two-user test on staging (needs signed scope file)")
    p.add_argument("scope"); p.add_argument("--folder"); p.add_argument("--name")
    args = parser.parse_args()
    try:
        if args.command == "serve":
            server.serve(args.host, args.port, secure_cookie=os.environ.get("COOKIE_SECURE") == "true",
                         trust_proxy=os.environ.get("TRUST_PROXY") == "true")
        elif args.command == "check":
            print_summary(do_check(args.folder, args.name))
        elif args.command == "fix":
            print_summary(do_fix(args.folder, args.name, args.apply))
        else:
            print_summary(do_live(args.scope, args.folder, args.name))
    except (PermissionError, FileNotFoundError, RuntimeError) as error:
        sys.exit(f"Stopped: {error}")


if __name__ == "__main__":
    main()
