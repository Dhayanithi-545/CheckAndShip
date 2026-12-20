"""Turn audit results into a report a non-technical founder reads in two minutes.

Writes report.md, report.html (prints cleanly to PDF), video-script.md and result.json.
Wording rules: calm, no "breach"/"leak", never "your app is secure", every claim backed by a check.
"""
import html
import json
from collections import Counter
from datetime import date
from pathlib import Path

from audit import SEVERITIES

REPORTS_DIR = Path(__file__).resolve().parent.parent / "reports"


def headline(findings, retested):
    if not findings:
        return "We found no issues in the checks we ran. That is not a guarantee; see Limits."
    counts = Counter(f["severity"] for f in findings)
    parts = [f"{counts[s]} {s}" for s in SEVERITIES if counts[s]]
    text = f"We found {', '.join(parts)} issue{'s' if len(findings) > 1 else ''}."
    if retested:
        fixed = sum(f["status"] == "fixed" for f in findings)
        text += f" After the fixes, {fixed} of {len(findings)} passed the re-test."
    return text


def actions(findings, fix_file):
    open_ = [f for f in findings if f["status"] == "open"]
    todo = []
    if any(f["check"] == "secret scan" and f["severity"] in ("critical", "high") for f in open_):
        todo.append("Rotate the exposed keys today (make new ones, delete the old ones), then move them to server-side settings.")
    if fix_file:
        todo.append(f"Review and apply the database fix `{Path(fix_file).name}` on staging, then on production.")
    elif any(f["check"] in ("rule review", "two-user test") for f in open_):
        todo.append("Fix the database rules listed below so each user can reach only their own rows.")
    if any(f["check"] == "code review" for f in open_):
        todo.append("Add a login check and limits to your AI endpoint, and verify the Stripe signature in your webhook.")
    return todo[:3] or ["Keep the checks running after each big change (re-run this check before launch)."]


def tested_lines(result):
    ran = ["Secret scan of the code (keys, .env files, source maps)",
           "Database rule review (Supabase RLS policies / Firebase rules)",
           "Server code review (AI endpoints, payment webhooks)"]
    not_ran = ["Production was not touched.",
               "Adding or deleting rows as another user was not tried, because it would change data.",
               "The checks read code patterns and can miss unusual code."]
    if result.get("live"):
        ran.append(f"Two-user test on the staging project ({len(result['live']['requests'])} requests, all logged)")
        if not result["intake"].get("files_scanned"):
            ran = ran[-1:]   # live-only report: the code checks did not run
            not_ran.insert(0, "The code was not checked in this report (run a code check too).")
    else:
        not_ran.insert(0, "The two-user test was not run (it needs a signed scope note and a staging project).")
    if result.get("ai_note"):
        ran.append(result["ai_note"] + " The AI only rewords; our checks decide every finding.")
    return ran, not_ran


def proof(f):
    return f["proof"] or f"Found by the {f['check']} in `{f['where']}`."


def retest_text(f, retested):
    if not retested:
        return "Not re-tested yet"
    if f["status"] == "open":
        return "Still open"
    return "Passed" if f["check"] == "two-user test" else "Passed the code re-check (confirm with the two-user test on staging)"


def to_markdown(result):
    i, findings, retested = result["intake"], result["findings"], result.get("retested", False)
    ran, not_ran = tested_lines(result)
    md = [f"# Launch Safety Check: {result['name']}", "",
          f"**Date:** {result['date']} | **Project tested:** {(result.get('live') or {}).get('project', 'code only (staging not tested)')} | "
          f"**Platform:** {i['platform']} | **Backend:** {i['backend']}", "",
          "## Headline", headline(findings, retested), "",
          "## Your 3 actions"] + [f"{n}. {a}" for n, a in enumerate(actions(findings, result.get("fix_file")), 1)]
    md += ["", "## What we tested"] + [f"- {x}" for x in ran] + ["", "**Not tested:**"] + [f"- {x}" for x in not_ran]
    md += ["", "## Findings"]
    for n, f in enumerate(findings, 1):
        md += [f"### {n}. {f['title']} — {f['severity'].capitalize()}",
               f"- **Why it matters:** {f.get('plain') or f['why']}",
               f"- **Proof:** {proof(f)}",
               f"- **Fix:** {f['fix']}",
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
        f"<div class='f {f['severity']}'><b>{n}. {e(f['title'])}</b> <span class='tag'>{f['severity']}</span>"
        f"<p><b>Why it matters:</b> {e(f.get('plain') or f['why'])}</p><p><b>Proof:</b> {e(proof(f))}</p>"
        f"<p><b>Fix:</b> {e(f['fix'])}</p><p><b>Re-test:</b> {retest_text(f, retested)}</p></div>"
        for n, f in enumerate(findings, 1))
    li = lambda items: "".join(f"<li>{e(x)}</li>" for x in items)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Launch Safety Check: {e(result['name'])}</title>
<style>body{{font:16px/1.55 system-ui,sans-serif;max-width:760px;margin:24px auto;padding:0 16px;color:#1c1c1c;background:#fff}}
h1{{font-size:26px}}.head{{font-size:19px;padding:14px;background:#f4f4f0;border-radius:8px}}
.f{{border-left:5px solid #999;padding:6px 14px;margin:14px 0;background:#fafafa}}.f p{{margin:4px 0}}
.critical{{border-color:#c62828}}.high{{border-color:#ef6c00}}.medium{{border-color:#f9a825}}.low{{border-color:#2e7d32}}
.tag{{font-size:12px;text-transform:uppercase;padding:2px 6px;border-radius:4px;background:#eee}}
@media print{{.f{{break-inside:avoid}}}}</style></head><body>
<h1>Launch Safety Check: {e(result['name'])}</h1>
<p>Date: {e(result['date'])} · Platform: {e(result['intake']['platform'])} · Backend: {e(result['intake']['backend'])}</p>
<p class="head">{e(headline(findings, retested))}</p>
<h2>Your 3 actions</h2><ol>{li(actions(findings, result.get('fix_file')))}</ol>
<h2>What we tested</h2><ul>{li(ran)}</ul><p><b>Not tested:</b></p><ul>{li(not_ran)}</ul>
<h2>Findings</h2>{cards or '<p>No findings in the checks we ran.</p>'}
<h2>Limits</h2><p>This check covers the tests listed above on {e(result['date'])}. It is not a guarantee that the app is secure.</p>
</body></html>"""


def video_script(result):
    findings = result["findings"]
    if not findings:
        return "# Video script\n\nNo findings: show the checks running and the clean result (about 1 minute).\n"
    fixed = [f for f in findings if f["status"] == "fixed"]
    worst = fixed[0] if result.get("retested") and fixed else findings[0]   # tell the story of a fix that passed
    live = [f for f in findings if f["check"] == "two-user test"]
    steps = [
        f"**0:00 Hook (15s).** \"The biggest thing we found: {worst['title']}.\"",
        ("**0:15 Show it (60s).** On staging, log in as test user A and show the request that returned user B's data. "
         f"Proof: {live[0]['proof']}") if live else
        f"**0:15 Show it (60s).** Open `{worst['where']}` and point at the problem. Explain why it matters: {worst['why']}",
        f"**1:15 The fix (45s).** Show the change: {worst['fix']}",
        "**2:00 Re-test (30s).** Run the same check again and show it now passes." if result.get("retested")
        else "**2:00 Re-test (30s).** After the fix is applied, run the check again and show it passes.",
        "**2:30 Your 3 actions (30s).** " + " ".join(f"({n}) {a}" for n, a in enumerate(actions(findings, result.get('fix_file')), 1)),
        "Rules: test accounts and fake data only. Hide keys and emails on screen. Calm tone, no fear words.",
    ]
    return f"# Video script: {result['name']} (about 3 minutes)\n\n" + "\n\n".join(steps) + "\n"


def save(result):
    """Write all report files into reports/<name>/ and return that folder."""
    result.setdefault("date", date.today().isoformat())
    folder = REPORTS_DIR / result["name"]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.md").write_text(to_markdown(result), encoding="utf-8")
    (folder / "report.html").write_text(to_html(result), encoding="utf-8")
    (folder / "video-script.md").write_text(video_script(result), encoding="utf-8")
    (folder / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return folder
