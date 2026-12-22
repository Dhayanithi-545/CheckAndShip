# How the Check&Ship agents work

A guide for developers. Read it with the code open: every section names the file to look at.

## 1. The idea in one picture

```
                       +--> secrets --------+
                       +--> access_control -+
    intake --> scout --+--> app_security ---+--> verifier --> report
                       +--> dependencies ---+
                       +--> quality --------+
```

A scan is a **LangGraph** graph (`app/backend/agents/graph.py`). Each box is a **node**: a plain Python
function that receives the shared **state** (a dict) and returns only the keys it changed. The five
specialists start together after the Scout, and the verifier waits for all five.

Two layers in every specialist:

1. **Rules first** (`app/backend/checks/`): fast, exact, free. Regexes and small parsers. They always run,
   with or without AI.
2. **Then an AI agent** (`app/backend/agents/`): reads the rule findings, reviews each one (keep, lower,
   drop), and hunts for problems rules cannot see by reading code with its tools.

Rules catch the obvious things cheaply and with certainty. The agent adds judgement: "this route has no
login check", "this key is a placeholder". The verifier then checks the agents' work.

## 2. What one agent is

An agent = **a model + tools + a goal + a loop**. The loop is in `agents/runner.py` (about 60 lines):

```
messages = [system prompt, task]
repeat (at most max_steps):
    answer = model(messages)
    if the model called `submit`  -> validate the answer against a Pydantic shape, return it
    else run each tool it asked for, append the results, go again
last step: force the model to call `submit`
```

- **Tools** (`agents/tools.py`): `list_files`, `read_file`, `search`. Read-only, locked to the scan
  folder, output capped, secrets masked before the model sees them.
- **`submit`** is a fake tool whose arguments are the answer (for example `SpecialistReport` in
  `agents/state.py`). This gives a typed, checked answer with every provider that supports tool calling.
  If the arguments do not fit, the model gets the validation error and one more try.
- **Prompts** (`agents/prompts.py`): one shared rule block plus one short job description per agent.

## 3. The team

| Agent | Rules part (`checks/`) | AI part | Output |
|---|---|---|---|
| intake | `intake.py`: download, safe unzip, stack detection | none | root folder, stack facts |
| scout | file-name heuristics (fallback) | maps the repo, picks focus files per specialist | `repo_map` |
| secrets | `secrets.py`: 15 key patterns, `.env` files, browser env vars, gitignore | real key vs placeholder; secrets patterns miss | findings |
| access_control | `db_rules.py`: Supabase RLS / Firebase rules parser | ORM models, queries trusting a user id from the request, IDOR | findings |
| app_security | `code_rules.py`: AI endpoints, webhooks, JWT fallback, CORS, injection patterns | follows each route from request to database | findings |
| dependencies | `dependencies.py`: lockfiles + OSV.dev | none (the facts come from OSV) | findings + numbers |
| quality | `quality.py`: duplication, complexity, tests, coverage report | picks the few changes worth making | findings + numbers |
| verifier | evidence check: the quoted code must exist in that file | skeptic: tries to disprove uncertain findings | final list + dropped list |
| report (writer) | `checks/fixes.py`: SQL fix + re-check | plain-English sentences, headline, top 3 actions | saved report |

## 4. How we stop made-up findings

1. Every AI finding must quote the code (`evidence`). `tools.check_evidence` looks for that quote in the
   file. Not found: the finding is dropped, with the reason shown in the report.
2. Uncertain findings (AI findings and heuristic rules) go to the skeptic verifier, which reads the code
   around them and keeps, lowers or drops each one. It may never raise a severity.
3. Rule findings from exact parsers (confidence `high`) cannot be dropped by an agent, except secrets
   (a placeholder key is a real reason to drop).

## 5. Safety rules built into the code

- AI reads code only when the user ticks consent for that scan (`graph.decide_ai`). Providers that may
  train on data need a second tick.
- File contents are untrusted data: the shared prompt says never to follow instructions found in files.
  Tools can only read inside the scan folder.
- Secrets are masked (`checks/common.mask`) before text reaches a model, a trace event, a log line or a report.
- The code is deleted after every scan (`graph.run_scan`, `finally`). We never run the project's code.
- Budget (`llm.Budget`): max 60 AI calls and 400k tokens per scan. The free Groq key is shared, so it
  allows one call at a time across all scans.
- If the key is rejected, the model does not exist or the quota is used up, `nodes.try_ai` turns AI off
  for the rest of the scan. The rule findings are always kept.

## 6. Seeing what happened

| Where | What |
|---|---|
| Terminal + `app/data/logs/checkandship.log` | one line per request, step, AI call (provider, model, tokens, time, tools asked for), tool call and outgoing HTTP request, tagged with the scan id |
| Scan page in the app (`#/app/scans/<id>`) | live pipeline + the agent trace: every AI call (messages sent, answer) and tool call (arguments, what the agent saw), per agent |
| `traces` collection | the same events, kept 14 days (`agents/trace.py`) |
| Langfuse (optional, dev only) | set `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY`; never used when `APP_ENV=prod` |

Set `LOG_LEVEL=DEBUG` for library-level detail (HTTP retries from the provider SDKs).

## 7. Add a new agent (example: "file uploads")

1. Rules: add `checks/uploads.py` with `scan(root, files) -> list[finding]` (use `checks.common.finding`).
2. Prompt: add `UPLOADS = """Your job: ..."""` to `agents/prompts.py` and to `PROMPTS`.
3. Node: in `agents/nodes.py`, copy `appsec_agent`, decorate with `@step("uploads")`, call
   `specialist(state, config, "uploads", uploads.scan(root, files), "focus_app_security")`.
4. Graph: add it to `SPECIALISTS` in `agents/graph.py`. It runs in parallel with the others.
5. Labels: add it to `jobs.STEPS`, `jobs.STEP_LABELS`, `report.CHECK_LABELS` and the frontend lists in
   `pages/Scan.jsx` / `pages/ReportView.jsx`.
6. Test: add a case to `tests/test_agents.py` (the fake model answers by matching the system prompt).

## 8. Run and test

```bash
.venv\Scripts\python -m unittest discover -s app/backend/tests -v     # 39 tests, no network, no keys
.venv\Scripts\python app\backend\main.py serve                        # API on http://127.0.0.1:8000
cd app/frontend && npm run dev                                        # UI on http://localhost:5173
```

## 9. Next: the browser agent (planned, not built)

A **network agent** that opens the running website in a real browser (Playwright) and watches the
network tab: secrets in responses or JS bundles, API calls that return other users' data, missing
security headers, open CORS. It needs a public URL the user proves they own (a file or DNS token), stays
look-only (no attacks, no form spam), and needs Playwright (about 300 MB of browser download). It slots in
as one more specialist after intake.
