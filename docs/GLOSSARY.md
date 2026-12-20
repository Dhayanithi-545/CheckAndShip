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
