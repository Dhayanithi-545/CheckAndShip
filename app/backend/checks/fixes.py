"""Fixes we can write safely by rules: Supabase SQL that only NARROWS access, never widens it.

Other findings get a written fix suggestion (from the rule or the agent) but no automatic change.
"""
import re
from datetime import datetime
from pathlib import Path

from checks.common import list_files
from checks.db_rules import review_supabase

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
    """The smallest SQL that closes the Supabase findings. Returns "" when there is nothing to fix."""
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
    """Save the fix as a new Supabase migration file inside `root`. Returns its path, or None."""
    root = Path(root).resolve()
    sql = build_fix_sql(root, list_files(root))
    if not sql:
        return None
    folder = root / "supabase" / "migrations"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{datetime.now():%Y%m%d%H%M%S}_checkandship_fixes.sql"
    path.write_text(sql, encoding="utf-8")
    return path


def compare(findings, after_ids):
    """Mark each finding fixed or still open, by matching ids against a re-check."""
    for f in findings:
        if f["source"] == "rule":
            f["status"] = "open" if f["id"] in after_ids else "fixed"
    return findings
