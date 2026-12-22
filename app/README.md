# Check&Ship app (SaaS)

Founders sign up, give their app's code (a zip or a public GitHub repo), and a team of AI agents checks it:
secrets, database access rules, server security, packages with known holes and code health. A skeptic
agent removes findings it cannot prove. They get a plain-English report, the database fix and a re-check.
How the agents work: [docs/AGENTS.md](../docs/AGENTS.md).

## Run it (Windows; on Linux use `.venv/bin/python`)
```bash
# once
python -m venv .venv
.venv\Scripts\python -m pip install -r app/backend/requirements.txt
cd app/frontend && npm install && cd ../..
copy app\backend\.env.example app\backend\.env        # then fill it in
copy app\frontend\.env.example app\frontend\.env

# every time (two terminals)
.venv\Scripts\python app\backend\main.py serve         # API on http://127.0.0.1:8000
cd app/frontend && npm run dev                         # UI on http://localhost:5173

# tests (no network, no keys needed)
.venv\Scripts\python -m unittest discover -s app/backend/tests -v
```
At start-up the server prints its settings (never the secret values) and stops with a clear message if
something is wrong, for example MongoDB not reachable. All logs: terminal and `app/data/logs/checkandship.log`.

## Settings
Backend (`app/backend/.env`, read only by `config.py`):

| Setting | What it does |
|---|---|
| `APP_ENV` | `dev` (your machine, http) or `prod` (cloud: https, Secure cookies, needs `SECRET_KEY` and `FRONTEND_URL`) |
| `HOST`, `PORT` | Where the API listens. Empty `HOST` = 127.0.0.1 in dev, 0.0.0.0 in prod |
| `FRONTEND_URL` | The frontend's address(es), comma-separated. Used for CORS and the CSRF check |
| `MONGO_URI`, `MONGO_DB` | MongoDB. Empty = local file `app/data/db.json` |
| `SECRET_KEY` | Signs ownership tokens. Required in prod |
| `GROQ_API_KEY`, `GROQ_MODEL` | The free AI for users without their own key |
| `LOG_LEVEL` | `INFO` (default) or `DEBUG` |
| `LANGFUSE_*` | Optional Langfuse tracing, dev only |

Frontend (`app/frontend/.env`, read only by `src/lib/config.js`): `VITE_API_URL`, the backend address.

## Dev and cloud
| | Frontend | Backend |
|---|---|---|
| Dev | `npm run dev` on http://localhost:5173, `VITE_API_URL=http://localhost:8000` | `APP_ENV=dev`, `FRONTEND_URL=http://localhost:5173` |
| Cloud, two URLs | static host (Vercel, Netlify, Cloudflare Pages), build with `VITE_API_URL=https://api.example.com` | any Python host (Render, Railway, Fly), `APP_ENV=prod`, `FRONTEND_URL=https://app.example.com`, `SECRET_KEY`, `MONGO_URI` |
| Cloud, one URL | `npm run build` with `VITE_API_URL` empty | the backend serves `app/frontend/dist` |

Cookies switch automatically: `SameSite=Lax` in dev and on one URL, `SameSite=None; Secure` when the
frontend is on another origin in prod.

## Files
```
app/
  backend/
    main.py          start here: `serve` + owner command-line tools (check, fix, live)
    config.py        the only file that reads settings; start-up checks
    logs.py          logging to terminal + file, scan ids, secret masking
    server.py        web API, uploads, rate limits, security headers
    jobs.py          background scans + progress the browser polls
    auth.py          accounts and sessions        db.py   MongoDB or JSON file
    report.py        report.md / report.html / video script
    live_test.py     two-user test on a staging Supabase project (ownership proof)
    ai.py            AI providers, key detection, model lists
    agents/          the agent team (LangGraph): graph, nodes, runner, prompts, tools, llm, trace, state
    checks/          rule checks: intake, secrets, db_rules, code_rules, dependencies, quality, fixes
    tests/           test_checks, test_api, test_agents (+ helpers)
  frontend/
    src/App.jsx      shell, login state, page switch
    src/pages/       Landing, Auth, NewCheck, Scan (live agents + trace), Reports, ReportView, LiveTest, Settings
    src/components/  ui (icons, buttons), AsciiField (background), Texture (stamps, tags, route)
    src/lib/         api, config (backend URL), router, aiSettings
    src/styles/      tokens (colours, type), base, app, landing
  demo-broken-app/   OUR app with 9 holes on purpose (fake keys): test fixture and sales proof
```

## Security (what protects users and us)
- Passwords: PBKDF2 hashes. Sessions: random tokens stored only as hashes; logout ends them.
- Five wrong passwords lock an email for 5 minutes. Rate limits per IP and per user.
- `HttpOnly` cookies plus an Origin check on every `POST`/`DELETE`. Strict security headers; report pages run no scripts.
- Uploaded code: unpacked with path, size and name checks into a temp folder, deleted after the scan. Never run.
- AI reads code only with the user's consent per scan; secrets are masked first; keys stay in the user's browser.
- Two-user test: only `https://<ref>.supabase.co`, after an ownership proof, staging only, no redirects.
- Account deletion removes the user, their reports and their sessions.
