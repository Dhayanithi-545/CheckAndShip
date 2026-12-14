---
name: vibe-app-audit
description: The Check&Ship audit method for apps built with AI tools on Supabase or Firebase - intake, secret scanning, database rule (RLS / Firebase rules) review, the two-user permission test on staging, auth and server-function review, AI endpoint cost caps, payment webhooks, severity rating, fix pull requests, re-testing, and how the agentic pipeline should be structured on free LLM tiers. Use this skill whenever building or running any part of the audit agent, designing checks, writing fixes for RLS policies or Firebase rules, building the broken demo app, rating findings, or deciding what the agent should test next, even if the user only says "check this app" or "add a check".
---

# Vibe-coded app audit method

Always apply `safe-security-testing` first. Active tests run only on staging with a signed scope.

## Pipeline (human approves each stage)
```
intake -> secret scan -> rule review -> code review -> two-user test -> severity -> fix PR -> re-test -> report
```
1. **Intake.** Check the signed scope file exists. Record: platform (Lovable, Bolt, v0, Replit, Cursor), backend (Supabase, Firebase, other), repo URL, staging project URL, auth method, tables/collections list.
2. **Secret scan.** Repo and the **built** JS bundle. Look for service-role keys, Stripe secret keys, OpenAI/other API keys, `.env` committed, source maps exposing source. Use existing tools (e.g. gitleaks) before writing your own. Public anon keys are expected; service-role keys in the browser are critical.
3. **Rule review.**
   - Supabase: every table in exposed schemas has RLS enabled **and** correct policies. Red flags: no policy, `using (true)`, policies that check only `auth.role() = 'authenticated'` (any logged-in user reads everything), `insert` without `with check`, missing `update`/`delete` restrictions, `security definer` functions callable by anyone, storage buckets public by mistake, views bypassing RLS.
   - Firebase: rules like `allow read, write: if true;` or `if request.auth != null;` without ownership checks.
4. **Code review (AI-assisted, in small chunks).** Auth flows, server/edge functions, payment webhooks (signature verified?), admin routes, AI endpoints (auth required? per-user rate limit? spending cap?), file uploads.
5. **Two-user test (the core).** On staging: create user A and user B. As A, try to read, change, delete B's rows in each table and B's files in storage. Also try as an anonymous visitor. Record every request and result. This proves whether rules **block** access, not just whether they exist.
6. **Severity.**
   - Critical: anyone can read/change other users' personal or payment data; secret keys in the browser.
   - High: any logged-in user can read all data; webhooks not verified; AI endpoint usable by anyone with no cap.
   - Medium: missing rate limits, overly broad storage, no backups.
   - Low: hygiene (headers, outdated packages without known exploit).
7. **Fix PR.** Smallest correct change: SQL migration for RLS policies, rules file change, move secret to server env, add webhook signature check. One finding per commit with a clear message. Never change behavior the founder did not ask for.
8. **Re-test.** Re-run the exact two-user test and scans. A finding is "fixed" only when the re-test passes.
9. **Report.** See `audit-report-writer`.

## Agent design notes
- Deterministic checks (secret scan, SQL/rules parsing, two-user test) decide findings. The LLM explains, prioritizes and drafts fixes; it never decides "secure" on its own.
- Send code to the LLM in small chunks with secrets redacted. Respect provider confidentiality rules in `safe-security-testing`.
- Free tiers change often: build a small provider router (Groq, Gemini, others) with caching and a request budget. One audit should need at most a few hundred calls.
- Keep a test fixture: our broken demo app with known findings. Every agent change must still find all of them (regression test).
- No local Supabase stack in Docker on the 7 GB laptop; use a free hosted Supabase project for the demo.

## Checks that will last (platforms are closing the simple ones)
Wrong-but-present policies; auth logic bugs; secrets in the bundle; AI endpoints with no cost cap; webhook flaws; no backups; apps on Bolt, v0, Replit, Cursor (no Lovable gate).

## Current facts to re-check before coding
Supabase stopped auto-exposing new tables to the Data API (enforced for existing projects from 30 Oct 2026). Lovable Security view redesigned 8 Dec 2026 (checks at publish, auto-fix, "publish anyway" still possible). Always check current Supabase/Firebase docs before writing policy SQL or rules.
