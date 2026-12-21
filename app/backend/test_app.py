"""Tests for Check&Ship. Run from the repo root:  python app/backend/test_app.py

The two-user test runs against a tiny FAKE Supabase started inside this file (our own code on
127.0.0.1), so no real backend is ever touched. The API tests use a temporary JSON database.
"""
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.pop("MONGO_URI", None)
import ai, audit, auth, db, live_test, main, report, server  # noqa: E402

TMP_DATA = Path(tempfile.mkdtemp())
db.DATA_DIR = auth.DATA_DIR = server.DATA_DIR = TMP_DATA          # never touch the real app/data
server.UPLOADS = TMP_DATA / "uploads"
db._store = db.JsonStore(TMP_DATA / "db.json")

DEMO = Path(__file__).resolve().parent.parent / "demo-broken-app"
DEMO_HOLES = {  # every hole planted in the demo app must always be found (regression test)
    "secret:Supabase secret key:src/supabaseClient.js", "rls-off:notes", "policy:orders:orders readable",
    "policy:profiles:profiles readable", "policy:orders:orders insert", "definer:all_orders",
    "ai-open:supabase/functions/ai-chat/index.ts", "webhook:supabase/functions/stripe-webhook/index.ts",
    "bucket:invoices"}


def demo_zip():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for path in DEMO.rglob("*"):
            if path.is_file():
                z.write(path, "demo-broken-app/" + path.relative_to(DEMO).as_posix())
    return buffer.getvalue()


class StaticChecks(unittest.TestCase):
    def test_demo_app_all_holes_found(self):
        result = audit.run_static(DEMO)
        self.assertEqual({f["id"] for f in result["findings"]}, DEMO_HOLES)
        self.assertEqual(result["intake"]["platform"], "Lovable")
        self.assertEqual(result["intake"]["backend"], "Supabase")

    def test_secret_value_is_hidden_in_findings(self):
        self.assertNotIn("sb_secret_FAKEdemoKEYforCheckAndShip000", json.dumps(audit.run_static(DEMO)))

    def test_fix_closes_database_holes_and_never_opens_access(self):
        result = main.do_fix(str(DEMO), name="test-fix")
        status = {f["id"]: f["status"] for f in result["findings"]}
        self.assertEqual(status["rls-off:notes"], "fixed")
        self.assertEqual(status["policy:orders:orders readable"], "fixed")
        self.assertEqual(status["bucket:invoices"], "fixed")
        self.assertEqual(status["secret:Supabase secret key:src/supabaseClient.js"], "open")  # needs a key rotation
        self.assertNotIn("using (true)", result["fix_sql"])
        self.assertFalse(list((DEMO / "supabase" / "migrations").glob("*checkandship*")), "original must stay untouched")

    def test_owner_scoped_policy_is_not_flagged(self):
        policy = {"cmd": "select", "roles": ["authenticated"], "using": "(select auth.uid()) = user_id", "check": None}
        self.assertIsNone(audit.policy_problem(policy))

    def test_firebase_open_rules(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "firestore.rules").write_text(
            "match /notes/{id} {\n  allow read, write: if true;\n}\nmatch /x/{id} {\n  allow read: if request.auth != null;\n}\n")
        self.assertEqual(sorted(f["severity"] for f in audit.run_static(folder)["findings"]), ["critical", "high"])
        shutil.rmtree(folder)


# ---------- fake Supabase for the two-user test ----------

ROWS = [{"id": 1, "user_id": "uid-a"}, {"id": 2, "user_id": "uid-b"}]


class FakeSupabase(BaseHTTPRequestHandler):
    leaky = True
    verify_token = "csh-test"

    def log_message(self, *args):
        pass

    def reply(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def rows_for_caller(self):
        wanted = parse_qs(urlparse(self.path).query).get("user_id", ["eq."])[0][3:]
        rows = [r for r in ROWS if not wanted or r["user_id"] == wanted]
        caller = {"Bearer tok-a": "uid-a", "Bearer tok-b": "uid-b"}.get(self.headers.get("Authorization", ""))
        return rows if self.leaky else [r for r in rows if r["user_id"] == caller]

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/rest/v1/rpc/checkandship_verify":
            return self.reply(self.verify_token)
        who = "a" if body["email"].startswith("a") else "b"
        self.reply({"access_token": f"tok-{who}", "user": {"id": f"uid-{who}"}})

    def do_GET(self):
        self.reply(self.rows_for_caller())

    def do_PATCH(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.reply(self.rows_for_caller())


class TwoUserTest(unittest.TestCase):
    creds = {"anon_key": "fake-public-key", "a_email": "a@test.local", "a_password": "x",
             "b_email": "b@test.local", "b_password": "x"}

    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeSupabase)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.host = f"127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def scope(self, **changes):
        scope = {"client": "test", "project_url": f"http://{self.host}", "environment": "staging",
                 "signed_by": "Test Owner", "signed_on": date.today().isoformat(),
                 "valid_until": (date.today() + timedelta(days=7)).isoformat(), "tests": ["two-user"],
                 "allowed_hosts": [self.host], "max_requests": 50,
                 "tables": [{"name": "notes", "owner_column": "user_id"}]}
        return {**scope, **changes}

    def test_refuses_without_scope_file(self):
        with self.assertRaises(PermissionError):
            live_test.load_scope("does-not-exist.json")

    def test_refuses_production(self):
        with self.assertRaises(PermissionError):
            live_test.require_permission(self.scope(environment="production"))

    def test_refuses_expired_scope(self):
        with self.assertRaises(PermissionError):
            live_test.require_permission(self.scope(valid_until="2020-01-01"))

    def test_refuses_host_not_allowed(self):
        with self.assertRaises(PermissionError):
            live_test.require_permission(self.scope(allowed_hosts=["someone-else.supabase.co"]))

    def test_refuses_without_ownership_proof(self):
        with self.assertRaises(PermissionError):
            live_test.run_two_user_test(self.scope(), self.creds, ownership_token="csh-wrong")

    def test_leaky_database_is_caught(self):
        FakeSupabase.leaky = True
        result = live_test.run_two_user_test(self.scope(), self.creds, ownership_token="csh-test")
        self.assertEqual({f["id"] for f in result["findings"]}, {"live-anon:notes", "live-read:notes", "live-update:notes"})
        self.assertTrue(all(f["proof"] for f in result["findings"]))

    def test_fixed_database_passes(self):
        FakeSupabase.leaky = False
        result = live_test.run_two_user_test(self.scope(), self.creds)
        self.assertEqual(result["findings"], [])
        self.assertGreater(len(result["requests"]), 4)


class AccountsAndAI(unittest.TestCase):
    def test_password_hash_and_token(self):
        stored = auth.hash_password("correct horse")
        self.assertTrue(auth.verify_password("correct horse", stored))
        self.assertFalse(auth.verify_password("wrong", stored))
        token = auth.make_token("user1")
        self.assertEqual(auth.read_token(token), "user1")
        self.assertIsNone(auth.read_token(token[:-1] + ("A" if token[-1] != "A" else "B")))   # changed token refused
        self.assertNotIn(token, json.dumps(db.get_store().find("sessions", {})))            # only the hash is stored
        auth.end_session(token)
        self.assertIsNone(auth.read_token(token))                                          # logout really ends it

    def test_free_ai_fallback_and_reason(self):
        findings = audit.run_static(DEMO)["findings"]
        os.environ.pop("GROQ_API_KEY", None)
        self.assertIn("GROQ_API_KEY is missing", ai.explain(findings, None))
        os.environ["GROQ_API_KEY"] = "gsk_test_not_real"
        try:
            self.assertEqual(ai.server_ai()["provider"], "groq")
            self.assertNotIn("gsk_", json.dumps(ai.server_ai_status()))   # the key never goes to the browser
        finally:
            os.environ.pop("GROQ_API_KEY")

    def test_bad_model_name_refused(self):
        findings = audit.run_static(DEMO)["findings"]
        note = ai.explain(findings, {"provider": "gemini", "key": "AIzaX", "model": "../../evil"})
        self.assertIn("not valid", note)

    def test_signup_rules(self):
        with self.assertRaises(auth.AuthError):
            auth.signup("not-an-email", "longenough", True)
        with self.assertRaises(auth.AuthError):
            auth.signup("x@test.local", "short", True)
        with self.assertRaises(auth.AuthError):
            auth.signup("x@test.local", "longenough", False)

    def test_detect_provider(self):
        cases = {"sk-ant-api03-abc": "anthropic", "sk-or-v1-abc": "openrouter", "gsk_abc": "groq",
                 "AIzaSyabc": "gemini", "sk-proj-abc": "openai", "random-key": None}
        for key, provider in cases.items():
            self.assertEqual(ai.detect_provider(key), provider, key)

    def test_ai_off_without_any_key_changes_nothing(self):
        os.environ.pop("GROQ_API_KEY", None)
        findings = audit.run_static(DEMO)["findings"]
        ai.explain(findings, None)
        self.assertFalse(any("plain" in f for f in findings))

    def test_redact(self):
        self.assertNotIn("sk_live_", ai.redact("key sk_live_abc123456789"))
        self.assertNotIn("x@y.com", ai.redact("mail x@y.com"))

    def test_report_wording(self):
        result = audit.run_static(DEMO)
        result.update(name="test-report", date="2026-12-20")
        md = report.to_markdown(result).lower()
        self.assertIn("not a guarantee", md)
        for word in ("breach", "leak", "your app is secure"):
            self.assertNotIn(word, md)

    def test_zip_with_unsafe_path_is_refused(self):
        bad = TMP_DATA / "bad.zip"
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("../../evil.txt", "x")
        dest = TMP_DATA / "unzip"
        dest.mkdir(exist_ok=True)
        with self.assertRaises(server.ApiError):
            server.unzip_safely(bad, dest)


class ApiEndToEnd(unittest.TestCase):
    """Sign up, upload the demo app as a zip, scan it, read the report, and check users are separated."""

    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def call(self, method, path, body=None, cookie="", raw=None, headers=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        request = urllib.request.Request(self.base + path, data=data, method=method,
                                         headers={"Cookie": cookie, **(headers or {})})
        try:
            with urllib.request.urlopen(request) as response:
                set_cookie = response.headers.get("Set-Cookie", "")
                self.last_headers = response.headers
                return response.status, json.loads(response.read() or b"null"), set_cookie.split(";")[0]
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.loads(error.read() or b"null"), ""

    def signup(self, email):
        status, _, cookie = self.call("POST", "/api/auth/signup",
                                      {"email": email, "password": "password123", "accept_terms": True})
        self.assertEqual(status, 200)
        return cookie

    def test_full_flow(self):
        self.assertEqual(self.call("GET", "/api/reports")[0], 401)   # logged out = refused
        alice = self.signup("alice@test.local")
        _, upload, _ = self.call("POST", "/api/uploads", cookie=alice, raw=demo_zip())
        status, scan, _ = self.call("POST", "/api/scans", {"source": upload, "mode": "fix", "name": "Demo"}, alice)
        self.assertEqual(status, 200, scan)
        self.assertEqual({f["id"] for f in scan["result"]["findings"]}, DEMO_HOLES)
        self.assertIn("6 of 9 passed", scan["headline"])
        self.assertNotIn(str(TMP_DATA), json.dumps(scan))               # server paths never shown
        self.assertFalse(list((TMP_DATA / "uploads").rglob("*.zip")))   # code deleted after scan
        _, listing, _ = self.call("GET", "/api/reports", cookie=alice)
        self.assertEqual([r["id"] for r in listing], [scan["id"]])

        bob = self.signup("bob@test.local")
        self.assertEqual(self.call("GET", f"/api/reports/{scan['id']}", cookie=bob)[0], 404)  # cannot see Alice's
        self.assertEqual(self.call("GET", "/api/reports", cookie=bob)[1], [])

    def test_security_headers_csrf_logout_and_delete(self):
        cookie = self.signup("dave@test.local")
        self.call("GET", "/api/auth/me", cookie=cookie)
        for header in ("Content-Security-Policy", "X-Frame-Options", "X-Content-Type-Options"):
            self.assertIn(header, self.last_headers)
        self.assertEqual(self.last_headers["Cache-Control"], "no-store")
        evil = self.call("POST", "/api/scans", {}, cookie, headers={"Origin": "https://evil.example"})
        self.assertEqual(evil[0], 403)                                              # cross-site request blocked
        self.call("POST", "/api/auth/logout", cookie=cookie)
        self.assertEqual(self.call("GET", "/api/auth/me", cookie=cookie)[0], 401)  # old cookie is dead
        _, _, cookie = self.call("POST", "/api/auth/login", {"email": "dave@test.local", "password": "password123"})
        self.assertEqual(self.call("DELETE", "/api/account", {"password": "wrong-pass"}, cookie)[0], 400)
        self.assertEqual(self.call("DELETE", "/api/account", {"password": "password123"}, cookie)[0], 200)
        self.assertEqual(self.call("GET", "/api/auth/me", cookie=cookie)[0], 401)  # account and sessions gone

    def test_live_test_only_reaches_supabase(self):
        cookie = self.signup("carol@test.local")
        status, body, _ = self.call("POST", "/api/live", {"project_url": "http://127.0.0.1:9999"}, cookie)
        self.assertEqual(status, 400)
        self.assertIn("Supabase", body["error"])


if __name__ == "__main__":
    try:
        unittest.main(verbosity=2)
    finally:
        shutil.rmtree(TMP_DATA, ignore_errors=True)
