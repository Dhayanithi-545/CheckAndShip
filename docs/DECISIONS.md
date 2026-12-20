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
