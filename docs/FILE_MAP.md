# File map

| Path | Purpose | Depends on |
|---|---|---|
| `app/backend/main.py` | Start here. Command line (`check`, `fix`, `live`, `serve`) and the local web server | audit, live_test, report, ai |
| `app/backend/audit.py` | Code checks: intake, secret scan, Supabase/Firebase rules, server code; writes the fix SQL; compares before/after | — |
| `app/backend/live_test.py` | Permission check + two-user test against a staging database | audit (for `finding`) |
| `app/backend/report.py` | Writes report.md, report.html, video-script.md, result.json | audit (for severity order) |
| `app/backend/ai.py` | Optional AI wording: Groq → Gemini router, disk cache, call budget, redaction | — |
| `app/backend/test_app.py` | 14 tests, including a fake local database for the two-user test | all of the above |
| `app/frontend/index.html` | Dashboard (served by main.py at http://127.0.0.1:8000) | main.py API |
| `app/frontend/landing.html` | Public sales page (static) | — |
| `app/demo-broken-app/` | Our app with 9 holes on purpose; test fixture and sales proof | — |
| `app/scope.example.json` | Template for the client's signed scope note | — |
| `.env.example` | Template for keys and test-user logins | — |
| `docs/BUILD_PLAN.md` | What we build and how phases map to files | — |

```
intake -> secret scan -> rule review -> code review -> two-user test (staging, signed scope) -> severity -> fix (copy) -> re-check -> report
  \_________________________ audit.py ________________________/   \_____ live_test.py _____/                \_ audit.py _/   \ report.py /
```
