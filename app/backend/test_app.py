"""Tests for Check&Ship. Run from the repo root:  python app/backend/test_app.py

The two-user test runs against a tiny FAKE database server started inside this file
(our own code on 127.0.0.1), so no real backend is ever touched.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ai, audit, live_test, main, report  # noqa: E402

DEMO = Path(__file__).resolve().parent.parent / "demo-broken-app"
DEMO_HOLES = {  # every hole planted in the demo app must always be found (regression test)
    "secret:Supabase secret key:src/supabaseClient.js", "rls-off:notes", "policy:orders:orders readable",
    "policy:profiles:profiles readable", "policy:orders:orders insert", "definer:all_orders",
    "ai-open:supabase/functions/ai-chat/index.ts", "webhook:supabase/functions/stripe-webhook/index.ts",
    "bucket:invoices"}


class StaticChecks(unittest.TestCase):
    def test_demo_app_all_holes_found(self):
        result = audit.run_static(DEMO)
        self.assertEqual({f["id"] for f in result["findings"]}, DEMO_HOLES)
        self.assertEqual(result["intake"]["platform"], "Lovable")
        self.assertEqual(result["intake"]["backend"], "Supabase")

    def test_secret_value_is_hidden_in_findings(self):
        text = json.dumps(audit.run_static(DEMO))
        self.assertNotIn("sb_secret_FAKEdemoKEYforCheckAndShip000", text)

    def test_fix_closes_database_holes_and_never_opens_access(self):
        result = main.do_fix(str(DEMO), name="test-fix")
        status = {f["id"]: f["status"] for f in result["findings"]}
        self.assertEqual(status["rls-off:notes"], "fixed")
        self.assertEqual(status["policy:orders:orders readable"], "fixed")
        self.assertEqual(status["bucket:invoices"], "fixed")
        self.assertEqual(status["secret:Supabase secret key:src/supabaseClient.js"], "open")  # needs a key rotation
        sql = Path(result["fix_file"]).read_text(encoding="utf-8")
        self.assertNotIn("using (true)", sql)
        self.assertFalse(list((DEMO / "supabase" / "migrations").glob("*checkandship*")), "original folder must stay untouched")

    def test_owner_scoped_policy_is_not_flagged(self):
        policy = {"cmd": "select", "roles": ["authenticated"], "using": "(select auth.uid()) = user_id", "check": None}
        self.assertIsNone(audit.policy_problem(policy))

    def test_firebase_open_rules(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "firestore.rules").write_text(
            "match /notes/{id} {\n  allow read, write: if true;\n}\nmatch /x/{id} {\n  allow read: if request.auth != null;\n}\n")
        severities = sorted(f["severity"] for f in audit.run_static(folder)["findings"])
        self.assertEqual(severities, ["critical", "high"])
        shutil.rmtree(folder)


# ---------- fake Supabase for the two-user test ----------

ROWS = [{"id": 1, "user_id": "uid-a"}, {"id": 2, "user_id": "uid-b"}]


class FakeSupabase(BaseHTTPRequestHandler):
    leaky = True

    def log_message(self, *args):
        pass

    def reply(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def rows_for_caller(self):
        query = parse_qs(urlparse(self.path).query)
        wanted = query.get("user_id", ["eq."])[0][3:]
        rows = [r for r in ROWS if not wanted or r["user_id"] == wanted]
        token = self.headers.get("Authorization", "")
        caller = {"Bearer tok-a": "uid-a", "Bearer tok-b": "uid-b"}.get(token)
        return rows if self.leaky else [r for r in rows if r["user_id"] == caller]

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        who = "a" if body["email"].startswith("a") else "b"
        self.reply({"access_token": f"tok-{who}", "user": {"id": f"uid-{who}"}})

    def do_GET(self):
        self.reply(self.rows_for_caller())

    def do_PATCH(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.reply(self.rows_for_caller())


class TwoUserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeSupabase)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.host = f"127.0.0.1:{cls.server.server_port}"
        os.environ.update(SUPABASE_ANON_KEY="fake-public-key", TEST_USER_A_EMAIL="a@test.local",
                          TEST_USER_A_PASSWORD="x", TEST_USER_B_EMAIL="b@test.local", TEST_USER_B_PASSWORD="x")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def scope(self, **changes):
        scope = {"client": "test", "project_url": f"http://{self.host}", "environment": "staging",
                 "signed_by": "Test Owner", "signed_on": date.today().isoformat(),
                 "valid_until": (date.today() + timedelta(days=7)).isoformat(), "tests": ["two-user"],
                 "allowed_hosts": [self.host], "max_requests": 50,
                 "tables": [{"name": "notes", "owner_column": "user_id"}]}
        scope.update(changes)
        path = Path(tempfile.mkdtemp()) / "scope.json"
        path.write_text(json.dumps(scope))
        return path

    def test_refuses_without_scope_file(self):
        with self.assertRaises(PermissionError):
            live_test.require_permission("does-not-exist.json")

    def test_refuses_production(self):
        with self.assertRaises(PermissionError):
            live_test.require_permission(self.scope(environment="production"))

    def test_refuses_expired_scope(self):
        with self.assertRaises(PermissionError):
            live_test.require_permission(self.scope(valid_until="2020-01-01"))

    def test_refuses_host_not_allowed(self):
        with self.assertRaises(PermissionError):
            live_test.require_permission(self.scope(allowed_hosts=["someone-else.supabase.co"]))

    def test_leaky_database_is_caught(self):
        FakeSupabase.leaky = True
        result = live_test.run_two_user_test(self.scope())
        self.assertEqual({f["id"] for f in result["findings"]}, {"live-anon:notes", "live-read:notes", "live-update:notes"})
        self.assertTrue(all(f["proof"] for f in result["findings"]))

    def test_fixed_database_passes(self):
        FakeSupabase.leaky = False
        result = live_test.run_two_user_test(self.scope())
        self.assertEqual(result["findings"], [])
        self.assertGreater(len(result["requests"]), 4)


class ReportAndAI(unittest.TestCase):
    def test_ai_off_by_default_and_changes_nothing(self):
        findings = audit.run_static(DEMO)["findings"]
        self.assertFalse(any("plain" in f for f in ai.explain(findings)))

    def test_redact(self):
        self.assertNotIn("sk_live_", ai.redact("key sk_live_abc123456789 mail x@y.com"))
        self.assertNotIn("x@y.com", ai.redact("mail x@y.com"))

    def test_report_wording(self):
        result = audit.run_static(DEMO)
        result.update(name="test-report", date="2026-12-20")
        md = report.to_markdown(result).lower()
        self.assertIn("not a guarantee", md)
        for word in ("breach", "leak", "your app is secure"):
            self.assertNotIn(word, md)


if __name__ == "__main__":
    unittest.main(verbosity=2)
