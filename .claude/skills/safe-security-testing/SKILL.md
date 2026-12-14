---
name: safe-security-testing
description: Legal, ethical and safety rules for Check&Ship security checks on vibe-coded apps - what may be observed passively, what needs written permission, staging-only active tests, handling client code and data, AI provider confidentiality, responsible disclosure, and what never to do in outreach. Use this skill before visiting, scanning, querying or testing ANY app, website, database, Supabase/Firebase project or API; whenever writing code that sends requests to a backend; when preparing proof for outreach; when handling client repositories, keys or data; when choosing which AI provider sees client code; and when a finding could be shared publicly. Apply it even for "quick checks", because one unauthorized query can be illegal.
---

# Safe and legal security testing

Check&Ship sells security checks, so we must be cleaner than the apps we test. The founder is solo, in India, with no legal team. India's IT Act s.43 imposes civil liability for unauthorized access **regardless of intent**, with no good-faith research exception found. The UK Computer Misuse Act has none either. The US DOJ good-faith policy is only a charging guideline. So: **be conservative.**

## The three zones

### Zone 1: Our own demo app (always allowed)
Our own Supabase/Firebase project with fake data, broken on purpose. Use it for videos, posts, teardowns, landing page proof, and to develop and test the agent. This is the **only** proof used before a sale.

### Zone 2: Someone else's live app WITHOUT written permission (look, never touch)
Allowed only: what the site serves to every visitor in a normal browser visit (page HTML, shipped JS bundle, response headers), viewed as a normal visitor.
**Never:**
- Send our own requests to their database, Data API, Firebase, storage or backend, even read-only, even with the public anon key that sits in their JS.
- Log in with test accounts, try other users' ids, or try to read records.
- Run scanners, fuzzers or crawlers against their backend.
- Use findings from their app in a sales message, post or teardown.
If something alarming is visible passively: do not dig further. Tell the founder; a private, no-strings note to the owner (security.txt or contact) is fine **without a sales pitch attached**.

### Zone 3: A client's app WITH written permission (staging only)
Before any active test, the client signs a one-page **permission + scope note**: which project, staging only, which tests (two-user test, rule review, secret scan), time window, who to contact, and that data stays private. Store it under `clients/<client>/` (git-ignored).
- Test only the **staging** project named in the note. Never production unless the note explicitly allows it.
- Use test accounts we create; use fake data.
- Stop and tell the client right away if you find real personal data exposed in production.

## Client code and data
- Client material lives only in `clients/` (git-ignored) and is deleted after delivery + 30 days (tell the client).
- Never commit client code, keys, data or reports to the Check&Ship repo.
- Rotate any secret we find: tell the client to rotate it; never use it.
- **AI providers:** free tiers may train on inputs (Gemini unpaid tier; many OpenRouter free models). Do not send client code to them unless the client agreed in writing, or use a provider/plan with no training on inputs. Ask the founder before choosing.
- Redact secrets and personal data before sending any code chunk to an AI model.

## Outreach and publishing
- Proof in outreach = our demo app only.
- Never say "your app is leaking" based on Zone 2 looks. Never fear-sell, never threaten to publish.
- Name a client or share their findings only with written agreement. Case studies are anonymized by default.
- Never call something a "breach" or "leak" unless it is confirmed. Use "exposed to anyone who asks" for confirmed staging findings.

## Code checklist (enforced in the agent)
- `require_permission(project)`: refuses to run any active test unless a signed scope file exists for that exact project and environment. Unit test: missing scope → refuses.
- Target allowlist: active requests go only to hosts in the scope file.
- Rate limit and request budget for every test run.
- No "force" flag that skips the permission check.
- Keys read from environment variables only.
