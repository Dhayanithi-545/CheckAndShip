# Decisions

Dhayanithi asked Claude (2026-12-20) to build all phases without stopping and to keep the file count small. So Claude made these choices. **Each one can be changed. Say which.**

## 2026-12-20: Build before the demand test
Options considered: A) sell first (CLAUDE.md plan), B) build the app first
Chosen: B (Dhayanithi's call)
Why: Dhayanithi wants the full tool ready. The demand test is still the real gate before spending more time.
Revisit if: day-14 gate fails (under 10 opt-ins, under 2 paid).

## 2026-12-20: No dependencies (Python standard library only)
Options considered: A) FastAPI + uvicorn + httpx, B) Flask + requests, C) stdlib only (`http.server`, `urllib`, `unittest`)
Chosen: C
Why: nothing to install, works the same on Windows and Ubuntu, fewer files and fewer moving parts to explain.
Revisit if: we need many users at once, a hosted API, or async work. Then move to FastAPI.

## 2026-12-20: Folder layout
Options considered: A) a `checkandship/` Python package with many modules, B) `app/backend` + `app/frontend` with 5 small Python files
Chosen: B
Why: Dhayanithi asked for few files and a frontend/backend split that is clear at a glance.
Revisit if: any file grows past about 400 lines.

## 2026-12-20: Frontend
Options considered: A) React + build step, B) one plain HTML file with inline CSS + JS, served by the backend
Chosen: B
Why: no Node, no build step, one file to read.
Revisit if: the dashboard needs many screens.

## 2026-12-20: Deterministic checks decide; AI only rewords
Options considered: A) LLM reviews code and decides findings, B) regex and parsers decide, LLM optional for wording
Chosen: B
Why: repeatable results, no false "secure", and no client code sent to AI providers.
Revisit if: we add AI code review for auth logic (phase 9+), always in small redacted chunks with client consent.

## 2026-12-20: AI providers
Options considered: Groq, Gemini free tier, OpenRouter free models
Chosen: Groq first (`openai/gpt-oss-120b`), Gemini (`gemini-3.8-flash`) as fallback only with written client consent. Off by default.
Why: Gemini's free tier may train on inputs. Groq's Llama models were retired in 2026, and GPT-OSS is its current production text model. Check https://console.groq.com/docs/models before changing.
Revisit if: a model is deprecated (calls start failing) or Groq's data policy changes.

## 2026-12-20: Fixes run on a copy
Options considered: A) edit the client's folder directly, B) fix a copy, re-check the copy, and only commit to a new git branch with `--apply`
Chosen: B
Why: never change the client's code by surprise. Nothing is pushed automatically.
Revisit if: never. This is a safety rule.

## 2026-12-20: Two-user test writes nothing
Options considered: A) also test insert and delete as another user, B) read + no-op update only
Chosen: B
Why: insert/delete would change the client's staging data. The report lists this under "Not tested".
Revisit if: a client asks for it in the scope note. Then add it with clean-up.

## 2026-12-20: Landing page hosting
Options considered: Cloudflare Pages, Render, Vercel Hobby
Chosen: Cloudflare Pages (free)
Why: Vercel Hobby forbids commercial use (from the GTM skill). The page is one static file.
Revisit if: we need a form backend.

## 2026-12-20: SaaS instead of a local tool
Options considered: A) local tool for Dhayanithi only, B) public SaaS where anyone signs up
Chosen: B (Dhayanithi's call). No payments yet.
Why: founders run checks themselves; Dhayanithi reviews and sells the fix service.
Revisit if: costs or abuse appear (then add payments, captcha, stricter limits).

## 2026-12-20: Bring your own AI key, free Groq fallback
Options considered: A) one server key for everyone, B) each user's own key, C) B plus a free server key when the user has none
Chosen: C. The provider is detected from the key prefix (sk-ant-, sk-or-, gsk_, AIza, sk-); if unknown, the user picks it and we list that key's models.
Why: zero AI cost for us; free keys work; Groq's free key keeps it working for users with no key.
Revisit if: the free Groq key hits its limits often.

## 2026-12-20: Frontend: Vite + React, designed with Hallmark
Options considered: A) plain HTML page, B) React + Vite with a Hallmark redesign (Cobalt theme in our teal)
Chosen: B. Our own mark (two cells, A and B, with a wall between) and a live character field as the background pattern.
Why: a SaaS needs login and several screens; Hallmark avoids the generic generated look.
Revisit if: we add a design system file (Hallmark `design.md`).

## 2026-12-20: Storage
Options considered: MongoDB only, JSON file only, both behind one interface
Chosen: both (db.py). MONGO_URI set = MongoDB, else app/data/db.json.
Why: works today with nothing installed; MongoDB later by adding one line to .env.

## 2026-12-22: Rebuild as a multi-agent system (replaces "AI only rewords" and "no dependencies")
Options considered: A) keep rules only, B) agents read code with consent, C) agents only with the user's own key
Chosen: B (Dhayanithi)
Why: rules alone said "no findings" on most real repos; AI agents are needed to find logic and access problems.
Guards: consent per scan, secrets masked, evidence check, skeptic verifier, budget, rules never lost.

## 2026-12-22: Agent engine
Options considered: A) own small orchestrator, B) FastAPI + own orchestrator, C) LangGraph
Chosen: C (Dhayanithi). Dependencies added: langgraph, langchain-core, langchain-openai, langchain-anthropic, langfuse.
Note: Groq, OpenRouter, OpenAI and Gemini all use langchain-openai (OpenAI-compatible APIs) to keep dependencies few.

## 2026-12-22: Agent tracing
Chosen: our own trace page (data in our database, masked, 14 days) + Langfuse in dev only (Dhayanithi).
Why: client code must not go to a third service in production.

## 2026-12-22: Browser / network-tab agent
Chosen: later phase (Dhayanithi). Design in docs/AGENTS.md section 9.

## 2026-12-22: Brand colour
Chosen: vermilion (orange-red) accent; Critical moved to darker crimson, High to amber; greens for Fixed/Low kept (Dhayanithi).

## 2026-12-22: Dependencies agent has no AI part
Why: the facts come from OSV.dev; "is the package really imported" is a code search. AI would add cost, not accuracy.

## 2026-12-23: Google and GitHub sign-in
Options considered: A) a hosted auth service (Auth0, Clerk, Supabase Auth), B) our own OAuth code flow on the server
Chosen: B (stdlib HTTP + `state` + PKCE, `oauth.py`)
Why: no new service or bill, the client secret and tokens never reach the browser, and it fits the existing session cookie.
Revisit if: we need SSO for teams, MFA or many more providers.

## 2026-12-23: Passwords never sent in the clear
Options considered: A) send the password over HTTPS (normal), B) send a PBKDF2 proof made in the browser, C) SRP/OPAQUE
Chosen: B. The network tab shows a proof, not the password; the server hashes the proof again.
Why: Dhayanithi asked that no password appear in the network tab; B does that with WebCrypto and no library. C is stronger but needs heavy crypto code.
Honest limit: the proof is still the Check&Ship credential, so HTTPS stays required. Accounts made before this change sign in once with Google/GitHub and set a new password.
Revisit if: we add MFA or move to passkeys (WebAuthn), the better long-term answer.

## 2026-12-23: Users' AI keys stored on the server, encrypted
Options considered: A) browser localStorage (old), B) memory only (re-paste every visit), C) server, AES-GCM encrypted
Chosen: C (`secretbox.py`, `cryptography` package; key derived from SECRET_KEY)
Why: no secret in the browser and none in scan requests; the browser only sees a hint. Same box holds GitHub tokens.
Revisit if: SECRET_KEY must rotate (then users re-save keys) or we move to a cloud key manager.
