# Check&Ship app

Point it at an app's code folder. It finds security holes, writes the fix, re-checks, and writes a plain-English report and video script.

**No installs needed.** Only Python 3.10+ (standard library). The commands are the same on Windows and Ubuntu (on Ubuntu, use `python3` instead of `python`). Run every command from the repo root.

## Files (what each one does)
```
app/
  backend/main.py        start here: command line + local web server
  backend/audit.py       code checks: platform, secret keys, database rules, server code; writes fixes
  backend/live_test.py   two-user test on a staging database (refuses without a signed scope file)
  backend/report.py      report.md, report.html, video-script.md
  backend/ai.py          optional AI wording (Groq -> Gemini), cached, max 3 calls a run
  backend/test_app.py    tests
  frontend/index.html    dashboard (served by main.py)
  frontend/landing.html  public sales page (static, host anywhere)
  demo-broken-app/       OUR app, broken on purpose: 9 known holes, fake keys
  scope.example.json     template for the client's signed permission + scope note
  reports/               output (git-ignored)
```
How the parts connect:
```
main.py ──> audit.py ──> report.py ──> reports/<name>/
   │            └─ writes fix SQL (on a copy) ─> audit.py again (re-check)
   ├──> live_test.py (only with signed scope) ─┘
   └──> ai.py (only if --ai is not "none")
```

## Run it
```bash
python app/backend/test_app.py                          # 14 tests, about 4 seconds
python app/backend/main.py check app/demo-broken-app     # code checks + report
python app/backend/main.py fix app/demo-broken-app      # write fix on a copy, re-check, report
python app/backend/main.py serve                        # dashboard: http://127.0.0.1:8000
```
The reports go to `app/reports/<name>/`. Open `report.html` in a browser and print it to PDF.

For a client:
1. Clone their repo into `clients/<client>/repo`. The `clients/` folder is git-ignored.
2. Run `check`. Then run `fix --apply`, which puts the fix on a new git branch `checkandship-fixes` in their repo. It does not push.
3. Push that branch and open the pull request yourself.

## Two-user test (staging only)
This test sends real requests, so it needs **written permission**.
1. The client signs the scope note. Save it as `clients/<client>/scope.json`, using `scope.example.json` as the template.
2. Fill in `.env` from `.env.example`: the public key and two **test** users that you created on their staging project.
3. Each test user needs at least one row in every table listed in the scope.
4. Run `python app/backend/main.py live clients/<client>/scope.json --folder clients/<client>/repo`.

The test refuses to run if any of these is true:
- the scope file is missing
- the environment is not `staging`
- today is outside the dates in the scope note
- the host is not in `allowed_hosts`

It stops after `max_requests` and pauses 0.2 s between requests. Every request is logged in `result.json`.

What it tries, for each table:
- A visitor (not logged in) reads the table.
- User A reads user B's rows.
- User A sends a **no-op** update to B's rows, setting the owner column to the value it already has.

It never inserts or deletes.

## Make the demo app live (for the video and as sales proof)
This uses our own free Supabase project with fake data only (Zone 1 in `safe-security-testing`).
1. Create a free Supabase project called `checkandship-demo`.
2. In the SQL editor, run `demo-broken-app/supabase/migrations/001_init.sql`.
3. In Authentication, add two users, for example `a@demo.test` and `b@demo.test`.
4. Insert one `notes` row and one `orders` row for each user, using their user ids. Add a `profiles` row with `id` = the user id.
5. Copy `scope.example.json` to `clients/demo/scope.json`. Set your project URL and today's dates. You sign it yourself, because it's your project.
6. Run the `live` command. You should see the holes. Then run the fix SQL from `app/reports/demo/fixed-code/supabase/migrations/` in the SQL editor and run `live` again. That re-test is the video.

## AI explanations (optional)
- `--ai no-training`: Groq only.
- `--ai any`: Groq, then the Gemini free tier. Gemini's free tier may train on inputs, so a client must agree in writing first.

Only finding titles and explanations are sent, with keys and emails removed. Client code is never sent. The AI only rewords; it never decides what is a finding. Model names are in `.env`. Check the provider docs if a call fails.
