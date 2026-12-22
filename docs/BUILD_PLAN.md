# Build plan — Check&Ship app

> **Superseded on 2026-12-22.** The app is now a LangGraph agent team. See `docs/AGENTS.md` (how it works), `docs/FILE_MAP.md` (files) and `app/README.md` (how to run). This file is kept as history.


Date: 2026-12-20. Dhayanithi asked to build all phases in one go with **as few files as possible**.

## What the app does
You point it at an app's code folder. It runs the Check&Ship audit and gives you a report.

```
intake -> secret scan -> rule review -> code review -> (two-user test, staging only) -> severity -> fix -> re-test -> report
```

- **Deterministic checks decide findings.** Plain Python rules (regex + small parsers) decide what is wrong. The AI only rewrites explanations in plain English, and only if allowed.
- **Safety is built in.** The live two-user test refuses to run without a signed scope file for that exact staging project. There is no "force" flag.

## Folder layout (13 files of code + demo)
```
app/
  README.md                 how to run everything
  backend/
    main.py                 CLI + small web server (API + serves the frontend)
    audit.py                intake, secret scan, rule review, code review, fixes
    live_test.py            permission check + two-user test (staging only)
    report.py               report (Markdown + HTML) + video script
    ai.py                   optional AI explanations: Groq -> Gemini router, cache, budget
    test_app.py             tests (runs the full pipeline on the demo app)
  frontend/
    index.html              the dashboard (one file: HTML + CSS + JS)
    landing.html            the public one-page sales site
  demo-broken-app/          OUR app, broken on purpose (Zone 1 proof, fake keys only)
    package.json
    supabase/migrations/001_init.sql
    src/supabaseClient.js
    supabase/functions/ai-chat/index.ts
    supabase/functions/stripe-webhook/index.ts
  scope.example.json        template for the signed permission + scope note
```

**Zero dependencies.** Only the Python standard library (Python 3.10+). Nothing to install, and it works the same on Windows and Ubuntu.

## Phases mapped to the build
| Phase | What gets built | Where |
|---|---|---|
| 0 Setup | branch, docs, decisions | `docs/` |
| 1 Demo app + landing page | broken demo app, landing page | `app/demo-broken-app/`, `frontend/landing.html` |
| 2 Demand test | **Not code. Dhayanithi does this.** Needs real outreach, so Claude cannot do it. | — |
| 3 Agent v0 | intake, secret scan, rule review | `audit.py` |
| 4 Agent v1 | two-user test with permission gate | `live_test.py` |
| 5 Report + video script | Markdown + HTML report, script | `report.py` |
| 6 Fix + re-test | fix migration on a new git branch, re-run checks | `audit.py`, `main.py` |
| 7 Router, caching, cost caps | Groq -> Gemini fallback, file cache, call budget | `ai.py` |
| 8 First paid checks | **Not code.** Needs real clients. | — |
| 9 Wider checks | webhooks, AI cost caps, Bolt/Replit/Cursor/v0 detection, Firebase rules | `audit.py` |
| 10–11 Monthly plan, launch | **Not code.** Business work. | — |

## Honest notes
- CLAUDE.md says "sell before building big". Dhayanithi chose to build first, so that is a conscious trade. The demand test (phase 2) is still the real gate.
- The two-user test is checked against a **local fake server** in the tests (our own code, Zone 1). It has not run against a real Supabase project yet. To do that, Dhayanithi creates a free Supabase project for the demo app (steps in `app/README.md`).
- The checks use regex and simple parsing, so they can miss unusual SQL. The report says so in "Limits".
