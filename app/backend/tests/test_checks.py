"""Rule checks, intake and the two-user test. Run all tests from the repo root:

    .venv\\Scripts\\python -m unittest discover -s app/backend/tests -v

The two-user test runs against a tiny FAKE Supabase started inside this file (our own code on
127.0.0.1), so no real backend is ever touched.
"""
import json
import shutil
import tempfile
import threading
import unittest
import zipfile
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from helpers import DEMO, DEMO_HOLES, TMP

import live_test
import report
from checks import code_rules, db_rules, quality, run_rules, secrets
from checks.common import list_files, mask
from checks.fixes import compare, write_fix
from checks.intake import IntakeError, describe_stack, parse_github_url, unzip_safely


def folder_with(files):
    root = Path(tempfile.mkdtemp(dir=TMP))
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


class RuleChecks(unittest.TestCase):
    def test_demo_app_all_holes_found(self):
        result = run_rules(DEMO)
        self.assertEqual({f["id"] for f in result["findings"]}, DEMO_HOLES)
        self.assertEqual(result["stack"]["platform"], "Lovable")
        self.assertIn("Supabase", result["stack"]["backend"])

    def test_every_finding_has_a_location(self):
        for f in run_rules(DEMO)["findings"]:
            self.assertTrue(f["file"], f["id"])

    def test_secret_value_is_hidden_in_findings(self):
        self.assertNotIn("sb_secret_FAKEdemoKEYforCheckAndShip000", json.dumps(run_rules(DEMO)))

    def test_fix_closes_database_holes_and_never_opens_access(self):
        copy = Path(tempfile.mkdtemp(dir=TMP)) / "app"
        shutil.copytree(DEMO, copy)
        findings = run_rules(copy)["findings"]
        fix = write_fix(copy)
        compare(findings, {f["id"] for f in run_rules(copy)["findings"]})
        status = {f["id"]: f["status"] for f in findings}
        self.assertEqual(status["rls-off:notes"], "fixed")
        self.assertEqual(status["policy:orders:orders readable"], "fixed")
        self.assertEqual(status["bucket:invoices"], "fixed")
        self.assertEqual(status["secret:Supabase secret key:src/supabaseClient.js:8"], "open")  # needs a key rotation
        self.assertNotIn("using (true)", fix.read_text())
        self.assertFalse(list((DEMO / "supabase" / "migrations").glob("*checkandship*")), "original must stay untouched")

    def test_owner_scoped_policy_is_not_flagged(self):
        policy = {"cmd": "select", "roles": ["authenticated"], "using": "(select auth.uid()) = user_id", "check": None}
        self.assertIsNone(db_rules.policy_problem(policy))

    def test_firebase_open_rules_including_multiline(self):
        root = folder_with({"firestore.rules": "match /notes/{id} {\n  allow read, write:\n    if true;\n}\n"
                                               "match /x/{id} {\n  allow read: if request.auth != null;\n}\n"})
        self.assertEqual(sorted(f["severity"] for f in run_rules(root)["findings"]), ["critical", "high"])

    def test_placeholders_and_example_env_are_not_secrets(self):
        root = folder_with({".env.example": "OPENAI_API_KEY=sk-proj-REALLOOKINGbutinexamplefile1234567890",
                            "src/config.js": 'const key = "sk-your-openai-key-xxxxxxxxxxxxxxxxxxxxxxxx";',
                            "package.json": '{"dependencies": {"react": "18.0.0"}}'})
        self.assertEqual(run_rules(root, "github")["findings"], [])

    def test_gitignored_env_in_zip_is_not_reported_but_committed_env_is(self):
        files = {".gitignore": ".env\nnode_modules\n", ".env": "MONGO_URI=x\nJWT_SECRET=y\n", "server.js": "x"}
        self.assertFalse([f for f in run_rules(folder_with(files), "zip")["findings"] if f["id"].startswith("env-file")])
        self.assertTrue([f for f in run_rules(folder_with(files), "github")["findings"] if f["id"].startswith("env-file")])

    def test_browser_env_secret_and_db_password(self):
        root = folder_with({".env.production": "VITE_SUPABASE_SERVICE_ROLE_KEY=abcd1234efgh5678ijkl\n",
                            "backend/db.js": 'mongoose.connect("mongodb+srv://admin:Sup3rS3cret@cluster0.abc.mongodb.net/app")'})
        ids = {f["id"].split(":")[0] for f in run_rules(root, "github")["findings"]}
        self.assertIn("browser-env", ids)
        self.assertIn("secret", ids)
        self.assertNotIn("Sup3rS3cret", json.dumps(run_rules(root, "github")))

    def test_server_code_patterns(self):
        root = folder_with({"server/package.json": '{"dependencies": {"express": "4.0.0"}}',
                            "server/auth.js": 'const secret = process.env.JWT_SECRET || "devsecret";\n'
                                              'User.find(req.body).then(x => x);\n'})
        ids = {f["id"].split(":")[0] for f in run_rules(root)["findings"]}
        self.assertTrue({"jwt-fallback", "nosql-body"} <= ids, ids)

    def test_mask_keeps_only_four_characters(self):
        self.assertEqual(mask("key=gsk_abcdefghijklmnopqrstuvwxyz"), "key=gsk_…[masked]")
        self.assertNotIn("pass", mask("mongodb://user:pass@host/db"))


class Quality(unittest.TestCase):
    def test_duplication_complexity_and_tests(self):
        block = "\n".join(f"    total = total + values[{i}] * weights[{i}]" for i in range(10))
        root = folder_with({
            "a.py": f"def one(values, weights):\n    total = 0\n{block}\n    return total\n",
            "b.py": f"def two(values, weights):\n    total = 0\n{block}\n    return total\n",
            "c.js": "function messy(a){ if(a){ if(a>1){ for(;;){ if(a&&b||c){ while(x){ if(y){} } } } } } return a ? 1 : 2 }\n",
        })
        metrics, found = quality.scan(root, list_files(root))
        self.assertGreater(metrics["duplication_percent"], 50)
        self.assertEqual(metrics["test_files"], 0)
        self.assertTrue(any(f["id"] == "dup:overall" for f in found))

    def test_reads_lcov_coverage(self):
        root = folder_with({"coverage/lcov.info": "SF:a.js\nLF:10\nLH:4\nend_of_record\n", "a.js": "x"})
        metrics, _ = quality.scan(root, list_files(root) + [root / "coverage/lcov.info"])
        self.assertEqual(metrics["coverage"]["percent"], 40.0)


class Intake(unittest.TestCase):
    def test_github_link_shapes(self):
        self.assertEqual(parse_github_url("https://github.com/a/b")[:2], ("a", "b"))
        self.assertEqual(parse_github_url("github.com/a/b.git"), ("a", "b", None, None))
        self.assertEqual(parse_github_url("https://www.github.com/a/b/tree/dev/apps/web"), ("a", "b", "dev", "apps/web"))
        self.assertEqual(parse_github_url("https://github.com/a/b?tab=readme#top")[:2], ("a", "b"))
        for bad in ("https://gitlab.com/a/b", "https://github.com/a", "file:///etc/passwd", ""):
            with self.assertRaises(IntakeError):
                parse_github_url(bad)

    def make_zip(self, entries):
        path = Path(tempfile.mkdtemp(dir=TMP)) / "x.zip"
        with zipfile.ZipFile(path, "w") as z:
            for name, data in entries.items():
                z.writestr(name, data)
        return path

    def test_unsafe_path_refused(self):
        with self.assertRaises(IntakeError):
            unzip_safely(self.make_zip({"../../evil.txt": "x"}), Path(tempfile.mkdtemp(dir=TMP)))

    def test_skips_node_modules_bad_names_and_binaries_without_crashing(self):
        big = "x" * 1000
        entries = {"app/src/index.js": "console.log(1)", "app/logo.png": "png",
                   "app/bad:name.js": "x", "app/con.js": "x"}
        entries.update({f"app/node_modules/pkg{i}/index.js": big for i in range(300)})
        root, stats = unzip_safely(self.make_zip(entries), Path(tempfile.mkdtemp(dir=TMP)))
        self.assertEqual(root.name, "app")
        self.assertEqual(stats["extracted"], 1)
        self.assertEqual(stats["skipped folder"], 300)
        self.assertEqual(stats["name not allowed on Windows"], 2)
        self.assertFalse((root / "node_modules").exists())

    def test_not_a_zip(self):
        bad = Path(tempfile.mkdtemp(dir=TMP)) / "x.zip"
        bad.write_bytes(b"hello")
        with self.assertRaises(IntakeError):
            unzip_safely(bad, Path(tempfile.mkdtemp(dir=TMP)))

    def test_monorepo_stack(self):
        root = folder_with({"frontend/package.json": '{"dependencies": {"react": "18", "vite": "5"}}',
                            "backend/package.json": '{"dependencies": {"express": "4", "mongoose": "8"}}',
                            "backend/server.js": "x", "frontend/src/App.jsx": "x"})
        stack = describe_stack(root, list_files(root))
        self.assertIn("Express", stack["frameworks"])
        self.assertIn("MongoDB", stack["backend"])
        self.assertEqual({p["path"]: p["kind"] for p in stack["parts"]}, {"backend": "server", "frontend": "web"})


class Reports(unittest.TestCase):
    def test_report_wording(self):
        rules = run_rules(DEMO)
        result = {"name": "t", "date": "2026-12-22", "intake": {"platform": "x", "backend": "y"},
                  "findings": rules["findings"]}
        md = report.to_markdown(result).lower()
        self.assertIn("not a guarantee", md)
        for word in ("breach", "leak", "your app is secure"):
            self.assertNotIn(word, md)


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

    def test_credentials_come_from_scope_file(self):
        with self.assertRaises(RuntimeError):
            live_test.credentials_from_scope(self.scope())
        self.assertEqual(live_test.credentials_from_scope(self.scope(credentials=self.creds)), self.creds)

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
