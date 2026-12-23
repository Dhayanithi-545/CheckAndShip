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
| `SECRET_KEY` | Signs ownership and OAuth state; encrypts saved AI keys and GitHub tokens. Required in prod; keep it stable |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | "Continue with Google". Empty = button hidden |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | "Continue with GitHub" and the repo picker. Empty = hidden |
| `OAUTH_REDIRECT_BASE` | Public address for `/api` that the providers send people back to (empty = first `FRONTEND_URL`) |
| `GROQ_API_KEY`, `GROQ_MODEL` | The free AI for users without their own key |
| `LOG_LEVEL` | `INFO` (default) or `DEBUG` |
| `LANGFUSE_*` | Optional Langfuse tracing, dev only |

Frontend (`app/frontend/.env`, read only by `src/lib/config.js`): `VITE_API_URL`, the backend address.

### Setting up Google and GitHub sign-in
All four values go in `app/backend/.env` (see `.env.example` for step-by-step notes). Register these callback
URLs exactly, with `<base>` = `OAUTH_REDIRECT_BASE` (dev: `http://localhost:5173`):
- Google: `<base>/api/auth/oauth/google/callback` (Google Cloud Console > Credentials > OAuth client ID > Web application)
- GitHub: `<base>/api/auth/oauth/github/callback` (GitHub > Settings > Developer settings > OAuth Apps)

The start-up log prints whether each provider is on and the exact callback address.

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
    auth.py          accounts, password proofs, sessions, Google/GitHub account rules, saved AI key
    oauth.py         Google/GitHub sign-in (code flow + state + PKCE) and the public-repo list
    secretbox.py     AES-GCM encryption for saved AI keys and GitHub tokens
    db.py            MongoDB or JSON file
    report.py        report.md / report.html / video script
    live_test.py     two-user test on a staging Supabase project (ownership proof)
    ai.py            AI providers, key detection, model lists
    agents/          the agent team (LangGraph): graph, nodes, runner, prompts, tools, llm, trace, state
    checks/          rule checks: intake, secrets, db_rules, code_rules, dependencies, quality, fixes
    tests/           test_checks, test_api, test_agents, test_auth (+ helpers)
  frontend/
    src/App.jsx      shell, login state, page switch
    src/pages/       Landing, Auth, NewCheck, Scan (live agents + trace), Reports, ReportView, LiveTest, Settings
    src/components/  ui (icons, buttons), AsciiField (background), Texture (stamps, tags, route)
    src/lib/         api, config (backend URL), router, passwordProof (password -> one-way proof)
    src/styles/      tokens (colours, type), base, app, auth (sign-in), landing
  demo-broken-app/   OUR app with 9 holes on purpose (fake keys): test fixture and sales proof
```

## Security (what protects users and us)
Full plan and audit: `docs/AUTH_SECURITY_PLAN.md`.
- **Passwords never leave the page.** The browser sends a PBKDF2 proof (100 000 rounds, salted with the email);
  the server hashes it again (600 000 rounds). Checked in a real browser: no request body contains the password.
- **Sessions:** random tokens in an `HttpOnly` cookie, stored only as hashes; logout ends them; "log out everywhere";
  expired sessions are deleted. Changing the password logs out other devices.
- **Login limits:** 5 wrong passwords from one IP for one email lock that pair for 5 minutes; rate limits per IP
  (right-most `X-Forwarded-For` in prod) and per user.
- **Google/GitHub:** code flow on the server with `state` + PKCE; the client secret and provider tokens never reach
  the browser; accounts link only on a provider-verified email. GitHub token (read-only, public repos) is encrypted.
- **Secrets at rest:** users' AI keys and GitHub tokens are AES-GCM encrypted; the browser only ever sees a hint
  (`gsk_TH…abcd`). Nothing secret is kept in localStorage or sessionStorage.
- `HttpOnly` cookies plus an Origin check on every `POST`/`DELETE`. Strict security headers; report pages run no scripts.
- Uploaded code: unpacked with path, size and name checks into a temp folder, deleted after the scan. Never run.
- AI reads code only with the user's consent per scan; secrets (incl. private keys, `password = "..."`) are masked first.
- Two-user test: only `https://<ref>.supabase.co`, after an ownership proof, staging only, no redirects. Its test
  passwords must reach Supabase, so they are sent once and used in memory only.
- Account deletion removes the user and everything of theirs: reports, scans, traces, uploads, sessions, saved secrets.
- Known open items: email verification (sign-up still says when an email exists), CAPTCHA, breached-password check.
