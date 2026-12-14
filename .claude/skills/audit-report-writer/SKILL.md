---
name: audit-report-writer
description: How to write Check&Ship audit reports, video scripts, case studies and teardown posts that a non-technical founder understands in two minutes and can act on - headline risk, findings in plain English with severity, proof, fixes, re-test results, and honest limits. Use this skill whenever creating, formatting or reviewing a client report, a video script, a fix summary, a case study, or a public teardown of the demo app, and whenever turning audit results into text, tables or HTML. Use it even for drafts, because overstated or scary wording damages trust.
---

# Writing Check&Ship reports

Readers are non-technical founders. They want: am I safe to launch, what is wrong, what do I do, is it fixed now. No jargon without a one-line explanation.

## Report structure (this order)
1. **Headline.** One sentence: "We found 2 critical and 1 high issue. After the fixes, all 3 passed the re-test." Or honestly: "We found no critical issues in what we tested."
2. **What we tested.** Date, project (staging), platform, backend, which checks ran, what was **not** tested.
3. **Findings.** For each: severity, plain-English title ("Any logged-in user can read every other user's orders"), why it matters (one sentence, a real-world consequence), proof (what test user A could do), the fix, re-test result.
4. **What we fixed.** Link to the pull request; one line per change.
5. **What you should do.** Max 3 actions (e.g. rotate this key, merge the PR, turn on backups).
6. **Limits.** A check is not a guarantee. List what was out of scope.

Skeleton: `assets/report-template.md`.

## Video script (2–4 minutes)
Hook (the worst finding in one sentence) → show user A seeing user B's data on staging → show the fix → show the re-test passing → the 3 actions. Never show real personal data; use test accounts.

## Writing rules
- Plain English, short sentences. Calm, not scary.
- Never say "your app is secure". Say "passed the checks we ran".
- Never call something a breach or leak unless confirmed. Never imply blame.
- Every claim backed by a test result. Never invent or round up.
- Redact keys, emails and personal data everywhere.
- Client name and findings stay private unless they agree in writing.

## Public posts and case studies
- Teardowns use our own demo app only.
- Client case studies: anonymized, with written agreement, no details that let anyone find the app.

## Formats
Markdown first, then one self-contained HTML file that prints cleanly to PDF. First screen: headline and the 3 actions.
