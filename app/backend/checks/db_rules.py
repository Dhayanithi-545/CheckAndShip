"""Rule check: database access rules. Can user A reach user B's rows?

- Supabase: rebuilds the final state of tables, RLS and policies from all .sql migrations.
- Firebase: firestore.rules / storage.rules (multi-line rules too) and database.rules.json.

The Access-control agent builds on these results and covers what rules cannot parse
(ORM schemas, queries that trust a user id from the request, server-side checks).
"""
import re

from checks.common import finding, line_of, line_text, read, rel

AGENT = "access_control"
CHECK = "rule review"


def sql_statements(text):
    """Split SQL into statements, dropping comments and function bodies."""
    text = re.sub(r"--[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"\$(\w*)\$.*?\$\1\$", "$$ $$", text, flags=re.S)
    text = re.sub(r"'(?:[^']|'')*'", lambda m: m.group(0).replace(";", ","), text)   # ; inside strings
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


def _line(root, where, needle):
    """Line number of the first case-insensitive match of `needle` in a file (1 if not found)."""
    text = read(root / where)
    m = re.search(needle, text, re.I)
    return (line_of(text, m.start()), line_text(text, line_of(text, m.start()))) if m else (1, "")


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
                if (m.group(1) or "public").lower() == "public":
                    tables.setdefault(m.group(2), {"file": where, "columns": "", "rls": None, "policies": {}})["rls"] = \
                        m.group(3).lower() == "enable"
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
            line, ev = _line(root, t["file"], rf"create table[^(]*\b{name}\b")
            found.append(finding(f"rls-off:{name}", CHECK, "critical",
                                 f"The '{name}' table has no security rules (RLS is off)",
                                 "If this table is exposed to the Data API (most Lovable/Bolt apps expose it), anyone with "
                                 "your public key can read, change and delete every row.",
                                 f"Turn on RLS for '{name}' and add 'owner only' policies.",
                                 agent=AGENT, file=t["file"], line=line, evidence=ev))
            continue
        if t["rls"] and not t["policies"]:
            found.append(finding(f"rls-no-policy:{name}", CHECK, "low",
                                 f"The '{name}' table is locked for everyone (RLS on, no policies)",
                                 "This is safe, but the app may not be able to read this table at all.",
                                 "Add owner-only policies if the app needs this table.", agent=AGENT, file=t["file"]))
        for pname, policy in t["policies"].items():
            if problem := policy_problem(policy):
                severity, text = problem
                line, ev = _line(root, policy["file"], rf"create policy\s+\"?{re.escape(pname)}\"?")
                found.append(finding(f"policy:{name}:{pname}", CHECK, severity,
                                     f"In the '{name}' table, {text}",
                                     f"The policy \"{pname}\" does not check that the row belongs to the user.",
                                     f"Replace policy \"{pname}\" with one that checks auth.uid() against the owner column.",
                                     agent=AGENT, file=policy["file"], line=line, evidence=ev))
    for fname, f in functions.items():
        line, ev = _line(root, f["file"], rf"function\s+(public\.)?{re.escape(fname)}\b")
        found.append(finding(f"definer:{fname}", CHECK, "high",
                             f"The database function '{fname}' skips security rules and anyone can call it",
                             "'security definer' functions run with full power, so RLS does not protect the data they return.",
                             f"Revoke public access to '{fname}', or rewrite it as 'security invoker'.",
                             agent=AGENT, file=f["file"], line=line, evidence=ev))
    for bucket, where in buckets.items():
        line, ev = _line(root, where, rf"'{re.escape(bucket)}'")
        found.append(finding(f"bucket:{bucket}", CHECK, "medium", f"The storage bucket '{bucket}' is public",
                             "Anyone who has or guesses a file link can download the file without logging in.",
                             f"Make '{bucket}' private and use signed (expiring) links.",
                             agent=AGENT, file=where, line=line, evidence=ev))
    return found, tables, functions, buckets


def review_firebase(root, files):
    found = []
    for path in files:
        where = rel(root, path)
        text = read(path)
        if path.name in ("firestore.rules", "storage.rules"):
            for m in re.finditer(r"allow\s+([\w,\s]+?)\s*:\s*if\s+([^;]+);", text, re.S):
                cond = compact(m.group(2))
                if cond == "true":
                    sev, who = "critical", "anyone, even visitors who are not logged in,"
                elif cond == "request.auth!=null":
                    sev, who = "high", "any logged-in user"
                else:
                    continue
                line = line_of(text, m.start())
                found.append(finding(f"firebase:{where}:{line}", CHECK, sev,
                                     f"In {path.name}, {who} can {' '.join(m.group(1).split())} this data (line {line})",
                                     "The rule does not check that the data belongs to the user.",
                                     "Use `if request.auth != null && request.auth.uid == userId` (match the owner id).",
                                     agent=AGENT, file=where, line=line, evidence=line_text(text, line)))
        elif path.name == "database.rules.json":
            for m in re.finditer(r'"\.(read|write)"\s*:\s*"?(true|auth\s*!=\s*null)"?', text):
                line = line_of(text, m.start())
                sev = "critical" if m.group(2) == "true" else "high"
                found.append(finding(f"firebase:{where}:{line}", CHECK, sev,
                                     f"In database.rules.json, '{m.group(1)}' is open to "
                                     f"{'everyone' if sev == 'critical' else 'any logged-in user'} (line {line})",
                                     "The rule does not check that the data belongs to the user.",
                                     "Use `auth != null && auth.uid === $uid` under a per-user path.",
                                     agent=AGENT, file=where, line=line, evidence=line_text(text, line)))
    return found


def scan(root, files):
    return review_supabase(root, files)[0] + review_firebase(root, files)
