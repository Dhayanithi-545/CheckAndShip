# File map

| Path | Purpose | Depends on |
|---|---|---|
| `app/backend/main.py` | Start here. `serve`, plus `check` / `fix` / `live` owner tools | config, logs, server, checks |
| `app/backend/config.py` | Reads all settings (env + `.env`); dev/prod; start-up checks | — |
| `app/backend/logs.py` | Logging: terminal + rotating file, scan ids, masking | — |
| `app/backend/server.py` | HTTP API, uploads, CORS/CSRF, cookies, serves `frontend/dist` | jobs, agents, auth, report |
| `app/backend/jobs.py` | Background scans, step progress, restart recovery | db |
| `app/backend/db.py` | MongoDB or JSON store; users, sessions, scans, traces, reports | config |
| `app/backend/auth.py` | Sign up, log in, sessions, delete account | db |
| `app/backend/report.py` | Report text: markdown, html, video script | checks.common |
| `app/backend/live_test.py` | Two-user test on staging Supabase | checks.common |
| `app/backend/ai.py` | AI providers, key detection, model list, two-user-test wording | config |
| `app/backend/agents/graph.py` | The LangGraph pipeline + `run_scan` | nodes, llm, trace |
| `app/backend/agents/nodes.py` | What each step does (rules + agent) | checks, runner, tools |
| `app/backend/agents/runner.py` | One agent's tool loop with a typed `submit` | llm, prompts |
| `app/backend/agents/prompts.py` | System prompts | — |
| `app/backend/agents/tools.py` | list_files / read_file / search + evidence check | checks.common |
| `app/backend/agents/llm.py` | Model choice, budget, limiter, logged calls | ai, config |
| `app/backend/agents/trace.py` | Trace recorder (LangChain callbacks) + Langfuse | db |
| `app/backend/agents/state.py` | Shared state + answer shapes (Pydantic) | — |
| `app/backend/checks/*.py` | Rule checks: intake, secrets, db_rules, code_rules, dependencies, quality, fixes | common |
| `app/backend/tests/` | 39 tests: rules, API, agents with a fake model | everything |
| `app/frontend/src/lib/config.js` | The backend URL (VITE_API_URL) | — |
| `app/frontend/src/pages/Scan.jsx` | Live pipeline + agent trace | lib/api |
| `app/frontend/src/pages/Landing.jsx` | Public landing page | components/Texture |
| `app/demo-broken-app/` | Our app with 9 holes on purpose | — |
| `docs/AGENTS.md` | How the agents work (developer guide) | — |

```
browser -> server.py -> jobs.py (background) -> agents/graph.py
   intake -> scout -> [secrets | access_control | app_security | dependencies | quality] -> verifier -> report
   each step: checks/<rules>.py first, then an AI agent (runner + tools) when consent and a key exist
   every step -> logs.py (terminal/file) + trace.py (scan page) + jobs.py (progress)
```
