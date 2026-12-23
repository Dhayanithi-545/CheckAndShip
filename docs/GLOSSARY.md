# Glossary

**RLS (Row Level Security)**: a Postgres/Supabase switch that makes the database check a rule for every row before showing or changing it. Off = no checks.
**Policy**: one RLS rule, for example "a user may read a note only if `user_id` is their own id".
**`auth.uid()`**: inside a Supabase policy, the id of the logged-in user making the request.
**`using (true)`**: a policy condition that is always true, so everyone passes. Usually a hole.
**`with check`**: the part of a policy that checks NEW data being added or changed (stops "insert a row as someone else").
**security definer function**: a database function that runs with the owner's full power and skips RLS.
**Public / anon / publishable key**: the key that is meant to be in browser code. Safe only when RLS is correct.
**Secret / service_role key**: a full-power key that skips RLS. Must never be in browser code.
**Data API**: Supabase's automatic web API for your tables (PostgREST). The browser talks to the database through it.
**Staging**: a copy of the app with test data, used for testing. Production is the real one with real users.
**Scope note**: the client's signed permission saying what we may test, where, and until when.
**Two-user test**: log in as test user A and try to read or change test user B's data. Proves rules really block access.
**No-op update**: an update that sets a value to what it already is, so nothing changes. It still shows whether the update was allowed.
**Webhook**: a message another service (like Stripe) sends to your server when something happens, like a payment.
**Webhook signature**: a code in the webhook's header that proves Stripe really sent it.
**Source map**: a file that maps the website's compressed code back to the original source code.
**Migration**: a numbered SQL file that changes the database structure. Run in order.
**Regression test**: a test that makes sure something that worked still works. Ours: every demo-app hole must still be found.
**Provider router**: code that tries one AI provider, and if it fails, tries the next.
**Deterministic**: gives the same answer every time for the same input (our checks). AI is not deterministic.
**stdlib (standard library)**: the modules that come with Python, so nothing needs installing.
**Agent**: an AI model in a loop with tools and a goal. It decides what to read next, then answers in a fixed shape.
**Tool (for an agent)**: a function the model may ask us to run, like `read_file`. We run it and give back the result.
**LangGraph**: a library that runs steps as a graph with shared state; steps can run in parallel.
**State**: the shared notebook every step reads and writes (a Python dict).
**Node**: one step in the graph (intake, scout, secrets, ...).
**Orchestrator**: the part that decides which agent runs when (our graph).
**Verifier / skeptic agent**: an agent whose only job is to try to prove the other agents' findings wrong.
**Evidence**: the exact lines of code a finding quotes. No evidence, no finding.
**Trace**: a recording of everything an agent did: each AI call, each tool call, inputs and outputs.
**Langfuse**: an outside service that shows traces nicely. We use it only in dev.
**Background job**: work the server does after it has already answered the browser.
**Polling**: the browser asking "how far along?" every few seconds.
**OSV.dev**: Google's free public database of known security holes in packages.
**Lockfile**: a file (package-lock.json, poetry.lock) that lists the exact version of every installed package.
**Code duplication**: the same block of code copy-pasted in several places.
**Cyclomatic complexity**: a count of decision points (if, for, while, &&) in a function. High = hard to test.
**Coverage**: the share of code lines that automated tests run.
**Consent**: the user's yes, per check, before AI may read their code.
**Budget (AI)**: a cap on AI calls and tokens per scan, so one scan cannot run up a bill.
**Rotating log file**: a log that starts a new file when it gets big, so it never fills the disk.
**CORS**: browser rule for which other websites may call an API and read the answer.
**SameSite cookie**: tells the browser when to send a cookie with requests from other sites.
**OAuth**: the standard way to "Continue with Google/GitHub": the provider confirms who you are and sends you back with a one-time code.
**Authorization code**: the one-time code the provider puts in the return link. Useless without our client secret.
**State (OAuth)**: a random value we set before sending you to the provider and check when you come back. Stops someone logging you into their account (login-CSRF).
**PKCE**: an extra one-time secret that proves the same server that started the sign-in is the one finishing it.
**Client ID / client secret**: our app's username and password at Google or GitHub. The secret stays on the server.
**Scope**: what an OAuth token is allowed to do. Ours: read profile and email; GitHub: public repos only.
**Password proof**: what the browser sends instead of the password: a slow one-way hash of it, salted with the email.
**AES-GCM**: a standard encryption method that also detects tampering. We use it for saved AI keys and GitHub tokens.
**HKDF**: a standard way to turn one secret (SECRET_KEY) into a separate key for one job.
**ReDoS**: a search pattern that takes forever on certain text and freezes the server.
**X-Forwarded-For**: a header proxies add with the visitor's IP. Only the last entry (added by our own proxy) can be trusted.
