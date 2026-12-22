"""Check&Ship entry point. Run it with the project's virtual environment:

  .venv\\Scripts\\python app\\backend\\main.py serve                 run the API (Windows)
  .venv/bin/python app/backend/main.py serve                       run the API (Linux/macOS)
  ... main.py check <code-folder> [--name X]                       owner tool: rule checks + report files
  ... main.py fix <code-folder> [--name X] [--apply]               owner tool: fix on a copy, re-check
  ... main.py live <scope.json> [--folder X]                       owner tool: two-user test (signed scope)

Settings come from app/backend/.env (see .env.example) or real environment variables.
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import config
import logs
from logs import log


def safe_name(name, folder):
    import re
    return re.sub(r"[^\w-]", "-", name or Path(folder).resolve().name)[:60]


def do_check(folder, name=None):
    import report
    from checks import run_rules
    rules = run_rules(folder)
    result = cli_result(rules, safe_name(name, folder), folder)
    result["report_folder"] = str(report.save(result))
    return result


def cli_result(rules, name, label):
    import report
    findings = rules["findings"]
    stack = rules["stack"]
    return {"name": name, "intake": {"app_folder": str(label), "platform": stack["platform"], "backend": stack["backend"],
                                     "files_scanned": stack["files_scanned"]},
            "findings": findings, "headline": report.headline(findings, False), "retested": False}


def do_fix(folder, name=None, apply=False):
    """Fix on a COPY of the code, re-check the copy, and report. --apply also commits the fix to a new git branch."""
    import report
    from checks import run_rules
    from checks.common import SKIP_DIRS
    from checks.fixes import compare, write_fix
    name = safe_name(name, folder)
    copy = report.REPORTS_DIR / name / "fixed-code"
    shutil.rmtree(copy, ignore_errors=True)
    shutil.copytree(folder, copy, ignore=shutil.ignore_patterns(*SKIP_DIRS))
    before = run_rules(copy)
    fix = write_fix(copy)
    result = cli_result(before, name, folder)
    if fix:
        compare(result["findings"], {f["id"] for f in run_rules(copy)["findings"]})
        result.update(retested=True, fix_file=str(fix), fix_sql=fix.read_text(encoding="utf-8"),
                      headline=report.headline(result["findings"], True))
        if apply:
            result["git"] = commit_fix(Path(folder), fix)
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
    import live_test
    import report
    from checks import run_rules
    scope = live_test.load_scope(scope_path)
    live = live_test.run_two_user_test(scope, live_test.credentials_from_scope(scope))
    base = run_rules(folder) if folder else {"stack": {"platform": "unknown", "backend": "Supabase", "files_scanned": 0},
                                             "findings": []}
    result = cli_result(base, safe_name(name or live["client"], folder or "live"), folder or scope["project_url"])
    result["findings"] = live["findings"] + result["findings"]
    result["live"] = live
    result["report_folder"] = str(report.save(result))
    return result


def print_summary(result):
    print(result["headline"])
    for f in result["findings"]:
        status = f"  [{f['status']}]" if result.get("retested") else ""
        print(f"  {f['severity'].upper():9}{f['title']}{status}")
    if result.get("git"):
        print("Git:", result["git"])
    print("Report:", result["report_folder"])


def serve(host, port):
    s = config.settings
    logs.setup(s.log_level, config.DATA_DIR / "logs")
    log("app").info("starting Check&Ship (Python %s)", sys.version.split()[0])
    for key, value in s.summary().items():
        log("app").info("  %-17s %s", key, value)
    problems = config.check_startup(s)
    if problems:
        for p in problems:
            log("app").error(p)
        sys.exit("Stopped: fix the settings above and start again.")
    try:
        from db import get_store
        get_store()
    except Exception as error:
        text = f"{type(error).__name__}: {error}"
        log("app").error("cannot open the database: %s", logs.mask(text)[:300])
        if "TLSV1_ALERT_INTERNAL_ERROR" in text or "SSL handshake failed" in text:
            log("app").error("MongoDB Atlas answers like this when this computer's IP address is not allowed. "
                             "Open Atlas > Security > Network Access and add your current IP (or 0.0.0.0/0 for testing).")
        sys.exit("Stopped: the database is not reachable. Check MONGO_URI (and that your IP is allowed in "
                 "MongoDB Atlas > Network Access), or leave MONGO_URI empty to use the local JSON store.")
    import jobs
    import server
    jobs.recover()
    server.serve(host, port)


def main():
    s = config.settings
    parser = argparse.ArgumentParser(description="Check&Ship launch safety check")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("serve", help="run the web API")
    p.add_argument("--host", default=s.host)
    p.add_argument("--port", type=int, default=s.port)
    p = sub.add_parser("check", help="rule checks + report")
    p.add_argument("folder"); p.add_argument("--name")
    p = sub.add_parser("fix", help="write fix, re-check on a copy, report")
    p.add_argument("folder"); p.add_argument("--name"); p.add_argument("--apply", action="store_true")
    p = sub.add_parser("live", help="two-user test on staging (needs signed scope file)")
    p.add_argument("scope"); p.add_argument("--folder"); p.add_argument("--name")
    args = parser.parse_args()
    try:
        if args.command == "serve":
            serve(args.host, args.port)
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
