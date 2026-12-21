"""Static checks on an app's code folder: intake, secret scan, rule review, code review, fixes.

Everything here only READS files on disk (and writes a fix file when asked).
Nothing is sent over the network, so it is safe to run on any code we were given.
"""
import base64
import json
import os
import re
from datetime import datetime
from pathlib import Path

SEVERITIES = ["critical", "high", "medium", "low"]
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".next", ".turbo"}
TEXT_SUFFIXES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".json", ".sql", ".py", ".html",
                 ".vue", ".svelte", ".rules", ".toml", ".yaml", ".yml", ".txt", ".map", ".env"}
SERVER_DIRS = {"functions", "api", "server", "backend", "netlify", "scripts"}
MAX_FILE_BYTES = 2_000_000


def finding(fid, check, severity, title, why, fix, where=""):
    """One problem we found. `fid` is a stable id so the re-test can match it."""
    return {"id": fid, "check": check, "severity": severity, "title": title,
            "why": why, "fix": fix, "where": where, "proof": "", "status": "open"}


# ---------- files ----------

def list_files(root):
    """All readable text files under root, skipping dependency and build caches."""
    files = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            path = Path(folder) / name
            if (path.suffix in TEXT_SUFFIXES or name.startswith(".env")) and path.stat().st_size <= MAX_FILE_BYTES:
                files.append(path)
    return sorted(files)


def read(path):
    return path.read_text(encoding="utf-8", errors="ignore")


def rel(root, path):
    return path.relative_to(root).as_posix()


def is_server_file(relpath):
    return bool(SERVER_DIRS & set(relpath.split("/")[:-1]))


# ---------- 1. intake ----------

def intake(root, files):
    """Guess the AI builder platform and the backend from the files."""
    package = read(root / "package.json") if (root / "package.json").exists() else ""
    markers = [("Lovable", "lovable-tagger" in package or (root / ".lovable").exists()),
               ("Bolt", (root / ".bolt").exists()),
               ("Replit", (root / ".replit").exists()),
               ("Cursor", (root / ".cursor").exists() or (root / ".cursorrules").exists()),
               ("v0", "v0" in package.lower() and "vercel" in package.lower())]
    platform = next((name for name, hit in markers if hit), "unknown")
    backends = []
    if (root / "supabase").exists() or "@supabase/supabase-js" in package:
        backends.append("Supabase")
    if any(p.name in ("firestore.rules", "database.rules.json", "firebase.json") for p in files) or '"firebase"' in package:
        backends.append("Firebase")
    return {"app_folder": str(root), "platform": platform,
            "backend": " + ".join(backends) or "unknown", "files_scanned": len(files)}


# ---------- 2. secret scan ----------

SECRET_PATTERNS = [
    ("Supabase secret key", r"sb_secret_[A-Za-z0-9_\-]{10,}"),
    ("Stripe live secret key", r"\b[sr]k_live_[A-Za-z0-9]{10,}"),
    ("Stripe test secret key", r"\bsk_test_[A-Za-z0-9]{10,}"),
    ("Anthropic API key", r"\bsk-ant-[A-Za-z0-9_\-]{20,}"),
    ("OpenAI API key", r"\bsk-(?!ant-)(?:proj-)?[A-Za-z0-9_\-]{20,}"),
    ("Groq API key", r"\bgsk_[A-Za-z0-9]{20,}"),
    ("GitHub token", r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    ("AWS access key", r"\bAKIA[0-9A-Z]{16}\b"),
    ("Private key", r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]
JWT_PATTERN = r"\beyJ[A-Za-z0-9_\-]+\.eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+"


def jwt_role(token):
    """Read the 'role' inside a Supabase JWT key (no signature check needed)."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload)).get("role", "")
    except (ValueError, IndexError):
        return ""


def redact(secret):
    return secret[:10] + "…(hidden)"


def scan_secrets(root, files):
    found = []
    for path in files:
        where = rel(root, path)
        if path.name.startswith(".env") and not path.name.endswith(".example"):
            found.append(finding(f"env-file:{where}", "secret scan", "high",
                                 f"A .env file with settings is inside the code ({where})",
                                 "Anyone who can see the code can see every key in this file.",
                                 "Delete the file from the repo, add `.env` to .gitignore, and rotate every key in it.", where))
        if path.suffix == ".map" and {"dist", "build", "public"} & set(where.split("/")):
            found.append(finding(f"source-map:{where}", "secret scan", "medium",
                                 f"A source map is shipped with the website ({where})",
                                 "It lets any visitor read your original source code.",
                                 "Turn off production source maps in the build settings.", where))
        text = read(path)
        hits = [(name, m) for name, pattern in SECRET_PATTERNS for m in re.finditer(pattern, text)]
        hits += [("Supabase service_role key", m) for m in re.finditer(JWT_PATTERN, text) if jwt_role(m.group()) == "service_role"]
        for name, match in hits:
            line = text.count("\n", 0, match.start()) + 1
            in_browser = not is_server_file(where)
            severity = "medium" if "test" in name else ("critical" if in_browser else "high")
            place = "in code that ships to the browser" if in_browser else "committed to the code"
            found.append(finding(f"secret:{name}:{where}", "secret scan", severity,
                                 f"{name} is {place} ({where}:{line})",
                                 "Anyone who finds this key can use your account with full power, skipping every security rule."
                                 if in_browser else "Anyone with access to the code can copy this key.",
                                 "Rotate the key now (make a new one, delete the old one). Keep it only in server-side environment variables.",
                                 f"{where}:{line}  value {redact(match.group())}"))
    return found


# ---------- 3a. rule review: Supabase SQL ----------

def sql_statements(text):
    """Split SQL into statements, dropping comments and function bodies."""
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"\$(\w*)\$.*?\$\1\$", "$$ $$", text, flags=re.S)
    return [" ".join(s.split()) for s in text.split(";") if s.strip()]


def clause(text, keyword):
    """Return the expression inside `keyword ( ... )`, matching nested brackets."""
    match = re.search(rf"\b{keyword}\s*\(", text, re.I)
    if not match:
        return None
    depth, start = 1, match.end()
    for i in range(start, len(text)):
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        if depth == 0:
            return text[start:i].strip()
    return None


NAME = r'(?:"?(\w+)"?\.)?"?(\w+)"?'   # optional schema, then name


def parse_supabase(root, files):
    """Read all .sql files in order and rebuild the final state of tables and policies."""
    tables, functions, public_buckets, revoked = {}, {}, {}, ""
    for path in [p for p in files if p.suffix == ".sql"]:
        where = rel(root, path)
        for stmt in sql_statements(read(path)):
            low = stmt.lower()
            if m := re.match(rf"create table (?:if not exists )?{NAME}\s*\((.*)\)", stmt, re.I):
                if (m.group(1) or "public").lower() == "public":
                    tables[m.group(2)] = {"file": where, "columns": m.group(3), "rls": False, "policies": {}}
            elif m := re.match(rf"alter table (?:only )?(?:if exists )?{NAME} (enable|disable) row level security", stmt, re.I):
                tables.setdefault(m.group(2), {"file": where, "columns": "", "rls": None, "policies": {}})["rls"] = m.group(3).lower() == "enable"
            elif m := re.match(rf'create policy ("[^"]+"|\w+) on {NAME}(.*)', stmt, re.I):
                rest = m.group(4)
                cmd = re.search(r"\bfor (select|insert|update|delete|all)\b", rest, re.I)
                roles = re.search(r"\bto (.+?)(?=\s+using\b|\s+with check\b|$)", rest, re.I)
                table = tables.setdefault(m.group(3), {"file": where, "columns": "", "rls": None, "policies": {}})
                table["policies"][m.group(1).strip('"')] = {
                    "cmd": cmd.group(1).lower() if cmd else "all",
                    "roles": [r.strip().lower() for r in roles.group(1).split(",")] if roles else [],
                    "using": clause(rest, "using"), "check": clause(rest, r"with check"), "file": where}
            elif m := re.match(rf'drop policy (?:if exists )?("[^"]+"|\w+) on {NAME}', stmt, re.I):
                tables.get(m.group(3), {}).get("policies", {}).pop(m.group(1).strip('"'), None)
            elif m := re.match(rf"create (?:or replace )?function {NAME}\s*\(([^)]*)\)", stmt, re.I):
                if "security definer" in low:
                    functions[m.group(2)] = {"args": m.group(3), "file": where}
            elif low.startswith("revoke"):
                revoked += low
            elif low.startswith("insert into storage.buckets") and "true" in low:
                if m := re.search(r"values\s*\(\s*'([^']+)'", stmt, re.I):
                    public_buckets[m.group(1)] = where
            elif m := re.match(r"update storage\.buckets set public\s*=\s*false where id\s*=\s*'([^']+)'", stmt, re.I):
                public_buckets.pop(m.group(1), None)
    functions = {n: f for n, f in functions.items() if f"function public.{n}" not in revoked and f"function {n}" not in revoked}
    return tables, functions, public_buckets


def compact(expr):
    return re.sub(r"\s+", "", (expr or "").lower())


def is_always_true(expr):
    return compact(expr).replace("(", "").replace(")", "") == "true"


def has_owner_check(expr):
    return bool(re.search(r"auth\.uid\(\)\)?=|=\(?(select)?auth\.uid\(\)", compact(expr)))


def is_any_logged_in(expr):
    e = compact(expr)
    return not has_owner_check(expr) and any(
        x in e for x in ("auth.role()='authenticated'", "auth.uid()isnotnull", "auth.jwt()isnotnull"))


def policy_problem(policy):
    """Return (severity, plain-English problem) for a policy, or None if it looks owner-scoped."""
    cmd = policy["cmd"]
    anyone = not policy["roles"] or bool({"public", "anon"} & set(policy["roles"]))
    who = "anyone, even visitors who are not logged in," if anyone else "any logged-in user"
    if cmd in ("select", "all") and is_always_true(policy["using"]):
        return ("critical" if anyone else "high"), f"{who} can read every row"
    if cmd in ("select", "all") and is_any_logged_in(policy["using"]):
        return "high", "any logged-in user can read every row"
    check = policy["check"] if policy["check"] is not None else (policy["using"] if cmd == "all" else None)
    if cmd in ("insert", "all") and (check is None or is_always_true(check) or is_any_logged_in(check)):
        return "high", "users can add rows in someone else's name"
    if cmd in ("update", "delete") and (is_always_true(policy["using"]) or is_any_logged_in(policy["using"])):
        return "high", f"users can {'change' if cmd == 'update' else 'delete'} other users' rows"
    return None


def review_supabase(root, files):
    tables, functions, buckets = parse_supabase(root, files)
    found = []
    for name, t in tables.items():
        if t["rls"] is False:
            found.append(finding(f"rls-off:{name}", "rule review", "critical",
                                 f"The '{name}' table has no security rules (RLS is off)",
                                 "If this table is exposed to the Data API (most Lovable/Bolt apps expose it), anyone with "
                                 "your public key can read, change and delete every row.",
                                 f"Turn on RLS for '{name}' and add 'owner only' policies.", t["file"]))
            continue
        if t["rls"] and not t["policies"]:
            found.append(finding(f"rls-no-policy:{name}", "rule review", "low",
                                 f"The '{name}' table is locked for everyone (RLS on, no policies)",
                                 "This is safe, but the app may not be able to read this table at all.",
                                 "Add owner-only policies if the app needs this table.", t["file"]))
        for pname, policy in t["policies"].items():
            if problem := policy_problem(policy):
                severity, text = problem
                found.append(finding(f"policy:{name}:{pname}", "rule review", severity,
                                     f"In the '{name}' table, {text}",
                                     f"The policy \"{pname}\" does not check that the row belongs to the user.",
                                     f"Replace policy \"{pname}\" with one that checks auth.uid() against the owner column.",
                                     policy["file"]))
    for fname, f in functions.items():
        found.append(finding(f"definer:{fname}", "rule review", "high",
                             f"The database function '{fname}' skips security rules and anyone can call it",
                             "'security definer' functions run with full power, so RLS does not protect the data they return.",
                             f"Revoke public access to '{fname}', or rewrite it as 'security invoker'.", f["file"]))
    for bucket, where in buckets.items():
        found.append(finding(f"bucket:{bucket}", "rule review", "medium",
                             f"The storage bucket '{bucket}' is public",
                             "Anyone who has or guesses a file link can download the file without logging in.",
                             f"Make '{bucket}' private and use signed (expiring) links.", where))
    return found, tables, functions, buckets


# ---------- 3b. rule review: Firebase ----------

def review_firebase(root, files):
    found = []
    for path in files:
        where = rel(root, path)
        if path.name in ("firestore.rules", "storage.rules"):
            for i, line in enumerate(read(path).splitlines(), 1):
                m = re.search(r"allow\s+([\w,\s]+):\s*if\s+(.+?);", line)
                if not m:
                    continue
                cond = compact(m.group(2))
                if cond == "true":
                    sev, who = "critical", "anyone, even visitors who are not logged in,"
                elif cond == "request.auth!=null":
                    sev, who = "high", "any logged-in user"
                else:
                    continue
                found.append(finding(f"firebase:{where}:{i}", "rule review", sev,
                                     f"In {path.name}, {who} can {m.group(1).strip()} this data (line {i})",
                                     "The rule does not check that the data belongs to the user.",
                                     "Use `if request.auth != null && request.auth.uid == userId` (match the owner id).",
                                     f"{where}:{i}"))
        elif path.name == "database.rules.json":
            for i, line in enumerate(read(path).splitlines(), 1):
                m = re.search(r'"\.(read|write)"\s*:\s*"?(true|auth\s*!=\s*null)"?', line)
                if m:
                    sev = "critical" if m.group(2) == "true" else "high"
                    found.append(finding(f"firebase:{where}:{i}", "rule review", sev,
                                         f"In database.rules.json, '{m.group(1)}' is open to "
                                         f"{'everyone' if sev == 'critical' else 'any logged-in user'} (line {i})",
                                         "The rule does not check that the data belongs to the user.",
                                         "Use `auth != null && auth.uid === $uid` under a per-user path.", f"{where}:{i}"))
    return found


# ---------- 4. code review (server functions, AI endpoints, webhooks) ----------

AI_HOSTS = ("api.openai.com", "api.anthropic.com", "generativelanguage.googleapis.com", "api.groq.com", "openrouter.ai")
AUTH_MARKERS = ("getuser", "getclaims", "verifyidtoken", "jwt.verify", "getserversession", "auth()", "currentuser")
LIMIT_MARKERS = ("ratelimit", "rate_limit", "quota", "budget", "max_requests", "usage_limit")
WEBHOOK_VERIFY = ("constructevent", "verifyheader", "stripe-signature", "webhooks.verify", "x-hub-signature")


def review_code(root, files):
    found = []
    for path in files:
        where = rel(root, path)
        if not is_server_file(where) or path.suffix not in (".js", ".ts", ".mjs", ".py", ".tsx", ".jsx"):
            continue
        text = read(path).lower()
        if any(h in text for h in AI_HOSTS):
            if not any(m in text for m in AUTH_MARKERS):
                found.append(finding(f"ai-open:{where}", "code review", "high",
                                     f"The AI endpoint in {where} can be used without logging in",
                                     "Anyone can call it in a loop and run up your AI bill.",
                                     "Check the user's login at the top of the function, then add a per-user daily limit.", where))
            elif not any(m in text for m in LIMIT_MARKERS):
                found.append(finding(f"ai-nocap:{where}", "code review", "medium",
                                     f"The AI endpoint in {where} has no spending cap",
                                     "One user can make unlimited AI calls on your account.",
                                     "Add a per-user daily limit and a monthly budget alert.", where))
        if "webhook" in where.lower() + text and "stripe" in text and not any(m in text for m in WEBHOOK_VERIFY):
            found.append(finding(f"webhook:{where}", "code review", "high",
                                 f"The payment webhook in {where} does not check Stripe's signature",
                                 "Anyone can send a fake 'payment succeeded' message and get paid features free.",
                                 "Verify the `stripe-signature` header with `stripe.webhooks.constructEventAsync` before trusting the event.",
                                 where))
    return found


# ---------- 5. fixes ----------

OWNER_COLUMNS = ("user_id", "owner_id", "profile_id", "author_id", "created_by")


def owner_column(columns):
    """Find which column holds the owner's user id."""
    for col in OWNER_COLUMNS:
        if re.search(rf"\b{col}\b", columns, re.I):
            return col
    if re.search(r"\bid\s+uuid\b[^,]*references\s+auth\.users", columns, re.I):
        return "id"
    return None


def own_policy(table, cmd, col):
    rule = f"(select auth.uid()) = {col}"
    body = {"select": f"using ({rule})", "insert": f"with check ({rule})",
            "update": f"using ({rule}) with check ({rule})", "delete": f"using ({rule})"}[cmd]
    return f'create policy "csh_{table}_{cmd}_own" on public.{table} for {cmd} to authenticated {body};'


def build_fix_sql(root, files):
    """Write the smallest SQL that closes the Supabase findings. Only narrows access, never widens it."""
    found, tables, functions, buckets = review_supabase(root, files)
    ids = {f["id"] for f in found}
    lines = ["-- Check&Ship fixes. Review before applying. Each block closes one finding.", ""]
    for name, t in tables.items():
        col = owner_column(t["columns"])
        bad = [p for p in t["policies"] if f"policy:{name}:{p}" in ids]
        if f"rls-off:{name}" not in ids and not bad:
            continue
        if not col:
            lines += [f"-- TODO: no owner column found in '{name}'. A human must write this policy.", ""]
            continue
        if f"rls-off:{name}" in ids:
            lines += [f"-- {name}: turn on RLS, each user sees and changes only their own rows",
                      f"alter table public.{name} enable row level security;"]
            lines += [own_policy(name, cmd, col) for cmd in ("select", "insert", "update", "delete")]
        for pname in bad:
            cmds = ["select", "insert", "update", "delete"] if t["policies"][pname]["cmd"] == "all" else [t["policies"][pname]["cmd"]]
            lines += [f'-- {name}: replace the too-open policy "{pname}" with an owner-only one',
                      f'drop policy if exists "{pname}" on public.{name};']
            lines += [own_policy(name, cmd, col) for cmd in cmds]
        lines.append("")
    for fname, f in functions.items():
        lines += [f"-- {fname}: nobody outside the database may call this. If the app needs it, rewrite it as 'security invoker'.",
                  f"revoke execute on function public.{fname}({f['args']}) from public, anon, authenticated;", ""]
    for bucket in buckets:
        lines += [f"-- {bucket}: make the bucket private. The app must use signed links (createSignedUrl).",
                  f"update storage.buckets set public = false where id = '{bucket}';", ""]
    return "\n".join(lines) if len(lines) > 2 else ""


def write_fix(root):
    """Save the fix as a new Supabase migration file. Returns its path, or None if nothing to fix."""
    root = Path(root).resolve()
    sql = build_fix_sql(root, list_files(root))
    if not sql:
        return None
    folder = root / "supabase" / "migrations"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{datetime.now():%Y%m%d%H%M%S}_checkandship_fixes.sql"
    path.write_text(sql, encoding="utf-8")
    return path


# ---------- run all static checks ----------

def run_static(root):
    """Run every static check and return intake info + findings, worst first."""
    root = Path(root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Folder not found: {root}")
    files = list_files(root)
    findings = scan_secrets(root, files) + review_supabase(root, files)[0] + review_firebase(root, files) + review_code(root, files)
    findings.sort(key=lambda f: SEVERITIES.index(f["severity"]))
    return {"intake": intake(root, files), "findings": findings}


def compare(before, after):
    """Mark each original finding fixed or still open, by matching ids."""
    still_open = {f["id"] for f in after["findings"]}
    for f in before["findings"]:
        f["status"] = "open" if f["id"] in still_open else "fixed"
    return before


def fix_and_recheck(root):
    """Check, write the fix INTO `root`, check again. Always pass a copy of the code, never the original."""
    before = run_static(root)
    fix_file = write_fix(root)
    result = compare(before, run_static(root))
    result.update(retested=True, fix_file=fix_file.name if fix_file else None,
                  fix_sql=fix_file.read_text(encoding="utf-8") if fix_file else "")
    return result
