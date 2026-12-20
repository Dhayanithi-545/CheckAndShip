# Learning log

## Phases 0–9 (code parts): full app build (2026-12-20)
Built: demo broken app (9 holes), static checks, two-user test with permission gate, fix + re-check, report + video script, AI router, dashboard, landing page, 14 tests.
Learned (things to be able to explain):
- Why "RLS on" is not enough: a policy like `using (true)` or `auth.role() = 'authenticated'` still lets users read each other's rows.
- Why the two-user test matters: it proves the rules BLOCK access, instead of only reading the SQL.
- Why the AI never decides findings: repeatable checks, and client code never leaves the machine.
- Why fixes only narrow access: an "owner only" policy replaces each bad policy for the same command, so nothing new is allowed.
- Why the live test has no "force" flag: unauthorized access is illegal in India (IT Act s.43), even with good intent.
Open questions:
- Run the live test on our own hosted demo project (needs a free Supabase project; steps in app/README.md).
- Groq data policy: confirm it does not train on inputs before using `--ai no-training` with a client.
- Set the contact email in the landing page and record the demo video.
Next: phase 2 demand test (Dhayanithi: outreach, Claude drafts messages).
