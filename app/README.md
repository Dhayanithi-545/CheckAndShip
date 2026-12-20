# Check&Ship app (SaaS)

Founders sign up, upload their app's code (a zip or a public GitHub repo), and get a plain-English report: open database rules, leaked keys, risky server code, and the database fix, re-checked. A two-user test runs on their own staging Supabase project after they prove they own it.

## Run it (Windows and Ubuntu)
```bash
# 1. Backend: only the Python standard library is needed
python app/backend/test_app.py                 # 24 tests

# 2. Frontend (Node 20+)
cd app/frontend && npm install && npm run build && cd ../..

# 3. Start: the Python server serves the API and the built React app
python app/backend/main.py serve               # http://127.0.0.1:8000
```
While you work on the UI, run `npm run dev` in `app/frontend` (http://localhost:5173). It sends `/api` calls to the Python server on port 8000.

Optional packages (`pip install -r app/requirements.txt`):
- `anthropic`: only needed when a user brings an Anthropic key.
- `pymongo`: only needed when `MONGO_URI` is set.

## Settings (`.env`, see `.env.example`)
| Setting | What it does |
|---|---|
| `GROQ_API_KEY` | The free AI for users with no key of their own. If it is missing, reports say exactly why AI is off; the checks still run. |
| `MONGO_URI` | Use MongoDB. Empty = a local JSON file in `app/data/`. |
| `SECRET_KEY` | Signs ownership tokens. Set it in production. |
| `COOKIE_SECURE=true` | Set it when the site runs on https (Secure cookie + HSTS). |
| `TRUST_PROXY=true` | Set it only behind Caddy or nginx. |

## Files
```
app/
  backend/
    main.py        start here: `serve` (the SaaS) + owner command-line tools
    server.py      web API, uploads, rate limits, security headers, serves frontend/dist
    auth.py        sign up / log in / log out / delete account, hashed DB sessions
    db.py          MongoDB if MONGO_URI is set, else app/data/db.json
    audit.py       the checks: secrets, Supabase/Firebase rules, server code; writes the fix
    live_test.py   two-user test (scope + ownership proof, no redirects, request budget)
    ai.py          bring-your-own-key AI (Anthropic, OpenAI, Gemini, Groq, OpenRouter) + free Groq fallback
    report.py      report.md / report.html / video script
    test_app.py    24 tests, including a fake Supabase and a full API run
  frontend/        Vite + React
    src/App.jsx           shell, login state, page switch
    src/pages/*.jsx       Landing, Auth, NewCheck, LiveTest, Reports, ReportView, Settings
    src/components/ui.jsx our mark, icons, keys, fields
    src/components/AsciiField.jsx  our background: a live character field
    src/tokens.css + base.css      design tokens (Hallmark, Cobalt theme in our teal)
    src/styles.css                 all the page styles
  demo-broken-app/  OUR app with 9 holes on purpose (fake keys) — test fixture and sales proof
```

## Security (what protects users and us)
- **Passwords:** stored as PBKDF2 hashes.
- **Sessions:** random tokens, stored only as hashes. Logout really ends the session.
- **Login:** takes the same time whether an email exists or not. Five wrong passwords lock that email for 5 minutes.
- **Rate limits:** 30 login/sign-up attempts per IP per hour. Each user gets 20 scans, 30 uploads and 5 live tests per hour.
- **Cookies and CSRF:** `HttpOnly` + `SameSite=Strict` cookies, plus an Origin check on every `POST`/`DELETE`.
- **Browser headers:** a strict content security policy, no framing, no caching of private data. Report pages run no scripts at all.
- **Uploaded code:** unpacked with limits on paths and real unpacked size, then deleted right after the scan. Users only ever see their own reports.
- **Two-user test:**
  - It only reaches `https://<ref>.supabase.co`, and never follows redirects.
  - The user must first run one SQL line in their own project, which proves ownership.
  - It is staging only, needs the user's confirmation, and reads data plus one no-op update. It never inserts or deletes.
- **AI keys:** a user's key stays in their browser and is never stored on the server. The AI sees only finding titles, never code.
- **Account deletion:** removes the user, their reports and their sessions.

Before going public: run behind Caddy or nginx with HTTPS, and set `SECRET_KEY`, `COOKIE_SECURE=true` and `TRUST_PROXY=true`.
