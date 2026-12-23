"""The web API end to end: sign up, upload, start a scan (background job), poll, read the report.
AI is off here (no keys), so the scan runs rules only. tests/test_agents.py covers the AI path."""
import json
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from helpers import DEMO_HOLES, TMP, demo_zip, proof

import server


class ApiEndToEnd(unittest.TestCase):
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
                self.last_headers = response.headers
                return response.status, json.loads(response.read() or b"null"), \
                    response.headers.get("Set-Cookie", "").split(";")[0]
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.loads(error.read() or b"null"), ""

    def signup(self, email):
        status, _, cookie = self.call("POST", "/api/auth/signup", {"email": email,
                                                                   "password_proof": proof(email, "password123"),
                                                                   "accept_terms": True})
        self.assertEqual(status, 200)
        return cookie

    def wait(self, scan_id, cookie, seconds=60):
        deadline = time.time() + seconds
        while time.time() < deadline:
            _, scan, _ = self.call("GET", f"/api/scans/{scan_id}", cookie=cookie)
            if scan["status"] in ("done", "failed"):
                return scan
            time.sleep(0.3)
        self.fail("scan did not finish")

    def test_full_flow_with_background_job(self):
        self.assertEqual(self.call("GET", "/api/reports")[0], 401)
        alice = self.signup("alice@test.local")
        _, upload, _ = self.call("POST", "/api/uploads", cookie=alice, raw=demo_zip())
        status, scan, _ = self.call("POST", "/api/scans", {"source": upload, "mode": "fix", "name": "Demo"}, alice)
        self.assertEqual(status, 202, scan)
        self.assertIn(scan["status"], ("queued", "running"))
        scan = self.wait(scan["id"], alice)
        self.assertEqual(scan["status"], "done", scan.get("error"))
        self.assertEqual(scan["steps"]["scout"]["status"], "done")
        _, rep, _ = self.call("GET", f"/api/reports/{scan['report_id']}", cookie=alice)
        self.assertEqual({f["id"] for f in rep["result"]["findings"]}, DEMO_HOLES)
        self.assertIn("6 of 9 passed", rep["headline"])
        self.assertIn("GROQ_API_KEY is empty", rep["result"]["ai_note"])        # AI off, and the report says why
        self.assertNotIn(str(TMP), json.dumps(rep))                      # server paths never shown
        self.assertFalse(list((TMP / "uploads").rglob("*.zip")))         # code deleted after the scan
        self.assertFalse(list(TMP.glob("scan-*")))
        _, events, _ = self.call("GET", f"/api/scans/{scan['id']}/trace", cookie=alice)
        self.assertTrue(any(e["kind"] == "step" and e["agent"] == "verifier" for e in events["events"]))
        _, later, _ = self.call("GET", f"/api/scans/{scan['id']}/trace?after=99999", cookie=alice)
        self.assertEqual(later["events"], [])

        bob = self.signup("bob@test.local")
        self.assertEqual(self.call("GET", f"/api/reports/{scan['report_id']}", cookie=bob)[0], 404)
        self.assertEqual(self.call("GET", f"/api/scans/{scan['id']}", cookie=bob)[0], 404)
        self.assertEqual(self.call("GET", f"/api/scans/{scan['id']}/trace", cookie=bob)[0], 404)
        self.assertEqual(self.call("GET", "/api/reports", cookie=bob)[1], [])

    def test_bad_inputs_get_clear_errors(self):
        cookie = self.signup("erin@test.local")
        status, body, _ = self.call("POST", "/api/scans", {"source": {"github_url": "https://gitlab.com/a/b"}}, cookie)
        self.assertEqual((status, "GitHub link" in body["error"]), (400, True))
        status, body, _ = self.call("POST", "/api/scans", {"source": {"upload_id": "abc"}}, cookie)
        self.assertEqual(status, 400)
        _, upload, _ = self.call("POST", "/api/uploads", cookie=cookie, raw=b"not a zip at all")
        _, scan, _ = self.call("POST", "/api/scans", {"source": upload}, cookie)
        scan = self.wait(scan["id"], cookie)
        self.assertEqual(scan["status"], "failed")
        self.assertIn("not a valid zip", scan["error"])
        self.assertEqual(scan["steps"]["intake"]["status"], "failed")

    def test_security_headers_csrf_logout_and_delete(self):
        cookie = self.signup("dave@test.local")
        self.call("GET", "/api/auth/me", cookie=cookie)
        for header in ("Content-Security-Policy", "X-Frame-Options", "X-Content-Type-Options"):
            self.assertIn(header, self.last_headers)
        self.assertEqual(self.last_headers["Cache-Control"], "no-store")
        self.assertEqual(self.call("POST", "/api/scans", {}, cookie, headers={"Origin": "https://evil.example"})[0], 403)
        ok = self.call("POST", "/api/scans", {}, cookie, headers={"Origin": "http://localhost:5173"})
        self.assertEqual(ok[0], 400)                                               # allowed origin passes CSRF check
        self.call("POST", "/api/auth/logout", cookie=cookie)
        self.assertEqual(self.call("GET", "/api/auth/me", cookie=cookie)[0], 401)
        dave = "dave@test.local"
        _, _, cookie = self.call("POST", "/api/auth/login", {"email": dave, "password_proof": proof(dave, "password123")})
        self.assertEqual(self.call("DELETE", "/api/account", {"password_proof": proof(dave, "wrong-pass")}, cookie)[0], 400)
        self.assertEqual(self.call("DELETE", "/api/account", {"password_proof": proof(dave, "password123")}, cookie)[0], 200)
        self.assertEqual(self.call("GET", "/api/auth/me", cookie=cookie)[0], 401)

    def test_cookie_flags_in_dev(self):
        status, _, _ = self.call("POST", "/api/auth/signup", {"email": "flag@test.local",
                                                              "password_proof": proof("flag@test.local", "password123"),
                                                              "accept_terms": True})
        self.assertIn("SameSite=Lax", self.last_headers["Set-Cookie"])
        self.assertIn("HttpOnly", self.last_headers["Set-Cookie"])

    def test_live_test_only_reaches_supabase(self):
        cookie = self.signup("carol@test.local")
        status, body, _ = self.call("POST", "/api/live", {"project_url": "http://127.0.0.1:9999"}, cookie)
        self.assertEqual(status, 400)
        self.assertIn("Supabase", body["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
