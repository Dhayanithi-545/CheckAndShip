"""Accounts, Google/GitHub sign-in, saved secrets and the security fixes of 2026-12-23.
No real provider is called: the code exchange, profile and GitHub API are replaced with fakes."""
import json
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

from helpers import TMP, proof

import ai
import auth
import oauth
import secretbox
import server
from agents.tools import make_tools
from checks.common import mask
from checks.intake import IntakeError, parse_github_url
from db import get_store


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


class AuthApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_port}"
        cls.real = (oauth.credentials, oauth.exchange_code, oauth.fetch_profile, oauth._request, ai.list_models)

    @classmethod
    def tearDownClass(cls):
        oauth.credentials, oauth.exchange_code, oauth.fetch_profile, oauth._request, ai.list_models = cls.real
        cls.httpd.shutdown()

    def call(self, method, path, body=None, cookie=""):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method, headers={"Cookie": cookie})
        try:
            with OPENER.open(req) as res:
                self.headers = res.headers
                return res.status, json.loads(res.read() or b"null")
        except urllib.error.HTTPError as error:
            with error:
                self.headers = error.headers
                raw = error.read()
                return error.code, (json.loads(raw) if raw and error.code != 302 else None)

    def cookies(self):
        return [c.split(";")[0] for c in self.headers.get_all("Set-Cookie") or []]

    def session(self):
        return next((c for c in self.cookies() if c.startswith("csh_session=") and c != "csh_session="), "")

    def signup(self, email, password="correct horse 1"):
        status, body = self.call("POST", "/api/auth/signup",
                                 {"email": email, "password_proof": proof(email, password), "accept_terms": True})
        self.assertEqual(status, 200, body)
        return self.session()

    # ---------- passwords never travel ----------

    def test_plain_password_refused_and_proof_works(self):
        status, body = self.call("POST", "/api/auth/signup",
                                 {"email": "plain@test.local", "password_proof": "hunter22", "accept_terms": True})
        self.assertEqual(status, 400)
        self.assertIn("plain passwords", body["error"])
        self.signup("proof@test.local")
        user = get_store().find_one("users", {"email": "proof@test.local"})
        self.assertTrue(user["password"].startswith("pbkdf2_sha256_proof$"))
        self.assertNotIn(proof("proof@test.local", "correct horse 1"), json.dumps(user))   # proof itself not stored
        status, me = self.call("POST", "/api/auth/login",
                               {"email": "proof@test.local", "password_proof": proof("proof@test.local", "correct horse 1")})
        self.assertEqual(status, 200)
        self.assertNotIn("password", me)
        self.assertFalse(any(k in json.dumps(me) for k in ("pbkdf2", "token", "secret")))

    def test_lockout_is_per_ip_and_email(self):
        self.signup("lock@test.local")
        for _ in range(5):
            self.call("POST", "/api/auth/login", {"email": "lock@test.local", "password_proof": "0" * 64})
        status, body = self.call("POST", "/api/auth/login",
                                 {"email": "lock@test.local", "password_proof": proof("lock@test.local", "correct horse 1")})
        self.assertEqual(status, 400)
        self.assertIn("Too many", body["error"])
        auth._failures.clear()
        # a stranger on another IP does not lock the owner out
        self.assertRaises(auth.AuthError, auth.login, "lock@test.local", "0" * 64, "9.9.9.9")
        self.assertEqual(auth.login("lock@test.local", proof("lock@test.local", "correct horse 1"), "1.1.1.1")["email"],
                         "lock@test.local")

    def test_wrong_types_give_400_not_500(self):
        status, _ = self.call("POST", "/api/auth/login", {"email": 5, "password_proof": ["x"]})
        self.assertEqual(status, 400)
        cookie = self.signup("types@test.local")
        status, _ = self.call("POST", "/api/live", {"project_url": 7, "tables": "x", "user_a": 3}, cookie)
        self.assertEqual(status, 400)

    def test_logout_everywhere_and_delete_removes_everything(self):
        first = self.signup("wipe@test.local")
        _, _ = self.call("POST", "/api/auth/login",
                         {"email": "wipe@test.local", "password_proof": proof("wipe@test.local", "correct horse 1")})
        second = self.session()
        user = get_store().find_one("users", {"email": "wipe@test.local"})
        get_store().insert("scans", {"id": "a" * 32, "user_id": user["id"], "created": "x"})
        get_store().insert("traces", {"scan_id": "a" * 32, "seq": 1})
        (TMP / "uploads" / user["id"]).mkdir(parents=True, exist_ok=True)
        self.assertEqual(self.call("POST", "/api/auth/logout-all", {}, first)[0], 200)
        self.assertEqual(self.call("GET", "/api/auth/me", cookie=second)[0], 401)   # the other device is out too
        _, _ = self.call("POST", "/api/auth/login",
                         {"email": "wipe@test.local", "password_proof": proof("wipe@test.local", "correct horse 1")})
        cookie = self.session()
        status, _ = self.call("DELETE", "/api/account",
                              {"password_proof": proof("wipe@test.local", "correct horse 1")}, cookie)
        self.assertEqual(status, 200)
        for collection, query in (("users", {"id": user["id"]}), ("scans", {"user_id": user["id"]}),
                                  ("traces", {"scan_id": "a" * 32}), ("sessions", {"user_id": user["id"]})):
            self.assertEqual(get_store().find(collection, query), [], collection)
        self.assertFalse((TMP / "uploads" / user["id"]).exists())

    # ---------- the AI key lives on the server, encrypted ----------

    def test_ai_key_saved_encrypted_and_never_returned(self):
        ai.list_models = lambda provider, key: ["llama-x", "llama-y"]
        cookie = self.signup("key@test.local")
        raw = "gsk_THIS_IS_A_FAKE_KEY_1234567890abcd"
        status, body = self.call("POST", "/api/ai/key", {"key": raw}, cookie)
        self.assertEqual(status, 200, body)
        self.assertNotIn(raw, json.dumps(body))
        self.assertEqual(body["user"]["ai_key"]["hint"], "gsk_TH…abcd")
        user = get_store().find_one("users", {"email": "key@test.local"})
        self.assertNotIn(raw, json.dumps(user))                                  # encrypted at rest
        self.assertEqual(auth.ai_settings(user["id"])["key"], raw)               # usable on the server
        _, me = self.call("GET", "/api/auth/me", cookie=cookie)
        self.assertNotIn(raw, json.dumps(me))
        self.assertEqual(self.call("POST", "/api/ai/model", {"model": "../x"}, cookie)[0], 400)
        self.assertEqual(self.call("POST", "/api/ai/model", {"model": "llama-y"}, cookie)[0], 200)
        self.call("DELETE", "/api/ai/key", None, cookie)
        self.assertIsNone(auth.ai_settings(user["id"]))

    def test_secretbox_tamper_and_purpose(self):
        sealed = secretbox.seal("abc", "ai-key")
        self.assertEqual(secretbox.open_(sealed, "ai-key"), "abc")
        self.assertIsNone(secretbox.open_(sealed, "github-token"))            # bound to its purpose
        self.assertIsNone(secretbox.open_(sealed[:-3] + "AAA", "ai-key"))       # tampered
        self.assertIsNone(secretbox.open_("garbage", "ai-key"))

    # ---------- Google / GitHub ----------

    def start_and_callback(self, provider, mode, profile, cookie="", terms=True, state=None):
        oauth.credentials = lambda p: ("client-id", "client-secret")
        oauth.exchange_code = lambda p, code, verifier: "provider-token-" + code
        oauth.fetch_profile = lambda p, token: dict(profile, token=token)
        status, _ = self.call("GET", f"/api/auth/oauth/{provider}/start?mode={mode}&terms={'1' if terms else '0'}",
                              cookie=cookie)
        self.assertEqual(status, 302)
        location = self.headers["Location"]
        params = urllib.parse.parse_qs(urllib.parse.urlparse(location).query)
        self.assertEqual(params["code_challenge_method"], ["S256"])                    # PKCE
        self.assertNotIn("client-secret", location)                                    # secret never in a URL
        state_cookie = next(c for c in self.cookies() if c.startswith("csh_oauth="))
        jar = "; ".join(c for c in (cookie, state_cookie) if c)
        self.call("GET", f"/api/auth/oauth/{provider}/callback?code=abc&state={state or params['state'][0]}", cookie=jar)
        return self.headers["Location"]

    def test_google_signup_then_login(self):
        profile = {"id": "g-123", "email": "gina@test.local", "email_verified": True, "name": "Gina"}
        location = self.start_and_callback("google", "signup", profile)
        self.assertTrue(location.endswith("#/app/new"), location)
        self.assertNotIn("token", location)
        cookie = self.session()
        _, me = self.call("GET", "/api/auth/me", cookie=cookie)
        self.assertEqual((me["email"], me["providers"], me["has_password"]), ("gina@test.local", ["google"], False))
        self.start_and_callback("google", "login", profile)                         # same Google id: logs in
        self.assertTrue(self.session())

    def test_oauth_refusals(self):
        unknown = {"id": "g-999", "email": "nobody@test.local", "email_verified": True}
        self.assertIn("oauth_error", self.start_and_callback("google", "login", unknown))   # login page never creates
        unverified = {"id": "g-998", "email": "x@test.local", "email_verified": False}
        self.assertIn("oauth_error", self.start_and_callback("google", "signup", unverified))
        forged = self.start_and_callback("google", "signup", unknown, state="forged-state")
        self.assertIn("expired", urllib.parse.unquote(forged))                         # login-CSRF blocked
        self.assertEqual(get_store().find("users", {"email": "nobody@test.local"}), [])

    def test_github_link_token_encrypted_and_repos(self):
        cookie = self.signup("dev@test.local")
        profile = {"id": 4242, "login": "devgit", "email": "other@test.local", "email_verified": True}
        location = self.start_and_callback("github", "link", profile, cookie=cookie)
        self.assertIn("connected=github", location)
        user = get_store().find_one("users", {"email": "dev@test.local"})
        self.assertEqual(user["github_login"], "devgit")
        self.assertNotIn("provider-token-abc", json.dumps(user))                     # encrypted at rest
        self.assertEqual(auth.github_token(user["id"]), "provider-token-abc")
        seen = {}

        def fake_github(url, data=None, headers=None):
            seen["url"], seen["auth"] = url, headers.get("Authorization")
            return 200, [{"full_name": "devgit/app", "name": "app", "html_url": "https://github.com/devgit/app",
                          "default_branch": "main", "private": False},
                         {"full_name": "devgit/secret", "name": "secret", "private": True}]
        oauth._request = fake_github
        status, body = self.call("GET", "/api/github/repos", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual([r["full_name"] for r in body["repos"]], ["devgit/app"])     # private repos never listed
        self.assertIn("visibility=public", seen["url"])
        self.assertNotIn("provider-token", json.dumps(body))                           # token never sent to the browser

    # ---------- other fixes ----------

    def test_masking_ref_and_search_guards(self):
        self.assertNotIn("hunter2hunter", mask('const password = "hunter2hunter";'))
        self.assertNotIn("MIIEabc", mask('"private_key": "-----BEGIN PRIVATE KEY-----\\nMIIEabc\\n-----END PRIVATE KEY-----"'))
        self.assertIn("getToken(req)", mask("const token = getToken(req);"))          # code stays readable
        self.assertRaises(IntakeError, parse_github_url, "https://github.com/a/b/tree/../../etc")
        (TMP / "redos").mkdir(exist_ok=True)
        (TMP / "redos" / "a.txt").write_text("a" * 500 + "!", encoding="utf-8")
        search = next(t for t in make_tools(TMP / "redos") if t.name == "search")
        self.assertIn("No matches", search.invoke({"pattern": "(a+)+$"}))              # searched as plain text, fast


if __name__ == "__main__":
    unittest.main(verbosity=2)
