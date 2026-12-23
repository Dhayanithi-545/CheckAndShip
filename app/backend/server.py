"""The web API for Check&Ship, plus serving the built React app (frontend/dist) when present.

Public:   POST /api/auth/signup | /api/auth/login | /api/auth/logout,  GET /api/auth/me,  GET /api/health
Logged in (session cookie):
  GET  /api/ai/status          is the free AI available
  POST /api/ai/models          check a user's AI key, return provider + models
  POST /api/uploads            raw .zip body -> {upload_id}
  POST /api/scans              start a scan (zip upload or public GitHub repo) -> 202 {scan}
  GET  /api/scans              my recent scans
  GET  /api/scans/<id>         progress of one scan (the page polls this every 2 s)
  GET  /api/scans/<id>/trace   what the agents saw and did (?after=<seq> for new events only)
  POST /api/live/verify-sql    SQL the user runs to prove they own a Supabase project
  POST /api/live               two-user test on that (staging) project
  GET  /api/reports, GET/DELETE /api/reports/<id>, GET /api/reports/<id>/<file>

Safety: users only ever see their own scans, traces and reports; code is unpacked to a temp
folder and deleted after the scan; live tests only reach https://<ref>.supabase.co after an
ownership check. Request bodies are never logged (they can hold passwords and keys).
"""
import json
import re
import time
import traceback
import uuid
from datetime import date, datetime, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import ai
import auth
import jobs
import live_test
import oauth
import report
from agents import graph, trace
from checks.common import SEVERITIES
from checks.intake import MAX_ZIP, IntakeError, parse_github_url
from config import DATA_DIR, DIST_DIR, settings
from db import get_store
from logs import log

UPLOADS = DATA_DIR / "uploads"
MAX_JSON = 1024 * 1024
LIMITS = {"scan": 20, "live": 5, "upload": 30, "auth": 30, "ai_check": 20, "oauth": 30, "repos": 60}
# per user per hour (auth and oauth: per IP)
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
                               "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
                               "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}
REPORT_CSP = "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"   # report.html: no scripts at all
SUPABASE_URL = re.compile(r"^https://([a-z0-9-]{8,40})\.supabase\.co/?$")
COOKIE = "csh_session"
_usage = {}   # (user_id, kind) -> [timestamps]


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def text(value, limit=256):
    """A string field from JSON, trimmed and capped. Numbers, lists and nulls become "" (no 500s)."""
    return value.strip()[:limit] if isinstance(value, str) else ""


def rate_limit(who, kind):
    now = time.time()
    recent = [t for t in _usage.get((who, kind), []) if now - t < 3600]
    if len(recent) >= LIMITS[kind]:
        label = "login or sign-up attempts" if kind == "auth" else f"{kind}s"
        raise ApiError(429, f"Limit reached: {LIMITS[kind]} {label} per hour. Please wait a bit.")
    _usage[(who, kind)] = recent + [now]


# ---------- scans ----------

def start_scan(user, body):
    """Check the request, create the job, start it in the background. Returns the scan document."""
    source = body.get("source") or {}
    mode = "check" if body.get("mode") == "check" else "fix"
    name = re.sub(r"[^\w .()-]", "", body.get("name") or "")[:60].strip()
    if source.get("upload_id"):
        upload_id = re.sub(r"[^a-f0-9]", "", str(source["upload_id"]))[:32]
        zip_path = UPLOADS / user["id"] / f"{upload_id}.zip"
        if not upload_id or not zip_path.is_file():
            raise ApiError(400, "Upload not found. Please upload the zip again.")
        src = {"kind": "zip", "zip_path": str(zip_path), "label": "uploaded zip"}
        name = name or "Uploaded zip"
    elif source.get("github_url"):
        url = str(source["github_url"]).strip()
        try:
            owner, repo, ref, _ = parse_github_url(url)
        except IntakeError as error:
            raise ApiError(400, str(error)) from None
        src = {"kind": "github", "url": url, "label": f"github.com/{owner}/{repo}"}
        name = name or repo
    else:
        raise ApiError(400, "Upload a zip or give a GitHub link.")
    rate_limit(user["id"], "scan")
    scan = jobs.create_scan(user["id"], src["label"], src["kind"])
    own_ai = auth.ai_settings(user["id"])   # the user's saved key, decrypted here; it never came from the browser
    params = {"source": src, "mode": mode, "name": name, "ai": own_ai,
              "consent": body.get("consent") is True, "consent_training": body.get("consent_training") is True}
    log("api").info("scan %s queued source=%s mode=%s ai=%s consent=%s", scan["id"][:8], src["label"], mode,
                    "own key" if own_ai else "free/none", params["consent"])
    jobs.submit(scan, lambda s: graph.run_scan(s, params))
    return public_scan(scan)


def public_scan(scan):
    return {k: scan.get(k) for k in ("id", "status", "created", "source", "kind", "steps", "error", "report_id",
                                     "started", "finished")}


# ---------- live two-user test ----------

def save_live_report(user, result, name, ai_note):
    result["name"] = re.sub(r"[^\w .-]", "", name or "Untitled check")[:60] or "Untitled check"
    result["date"] = date.today().isoformat()
    result["ai_note"] = ai_note
    result["actions"] = report.actions(result["findings"], result.get("fix_file"))
    result["headline"] = report.headline(result["findings"], False)
    doc = {"id": uuid.uuid4().hex, "user_id": user["id"], "name": result["name"],
           "created": datetime.now(timezone.utc).isoformat(), "headline": result["headline"],
           "counts": {s: sum(f["severity"] == s for f in result["findings"]) for s in SEVERITIES},
           "result": result}
    get_store().insert("reports", doc)
    return doc


def ownership_token(user, host):
    return "csh-" + auth.sign(f"{user['id']}|{host}")[:24]


def verify_sql(user, body):
    m = SUPABASE_URL.match((body.get("project_url") or "").strip())
    if not m:
        raise ApiError(400, "Use your Supabase project URL, like https://abcd1234efgh5678ijkl.supabase.co")
    token = ownership_token(user, m.group(0).rstrip("/"))
    sql = (f"create or replace function public.checkandship_verify() returns text language sql as $$ select '{token}' $$;\n"
           "grant execute on function public.checkandship_verify() to anon;\n"
           "-- After testing you can remove it: drop function public.checkandship_verify();")
    return {"sql": sql}


def run_live(user, body):
    url = text(body.get("project_url")).rstrip("/")
    if not SUPABASE_URL.match(url):
        raise ApiError(400, "Only Supabase project URLs (https://<ref>.supabase.co) can be tested.")
    if not (body.get("confirm_staging") is True and body.get("confirm_owner") is True):
        raise ApiError(400, "Please confirm this is a staging project that you own or may test.")
    tables = body.get("tables") if isinstance(body.get("tables"), list) else []
    tables = [t for t in tables if isinstance(t, dict)]
    if not 1 <= len(tables) <= 20 or not all(re.fullmatch(r"\w{1,63}", text(t.get("name"))) and
                                             re.fullmatch(r"\w{1,63}", text(t.get("owner_column"))) for t in tables):
        raise ApiError(400, "Add 1 to 20 tables, each with a name and the column that holds the owner's user id.")
    a = body.get("user_a") if isinstance(body.get("user_a"), dict) else {}
    b = body.get("user_b") if isinstance(body.get("user_b"), dict) else {}
    # Supabase needs the real test passwords, so they arrive once in this request. They live only in
    # memory for this test: never stored, logged, traced or sent back.
    creds = {"anon_key": text(body.get("anon_key"), 2048), "a_email": text(a.get("email")),
             "a_password": text(a.get("password")), "b_email": text(b.get("email")), "b_password": text(b.get("password"))}
    if not all(creds.values()):
        raise ApiError(400, "Fill in the public key and both test users.")
    rate_limit(user["id"], "live")
    host = url.removeprefix("https://")
    today = date.today().isoformat()
    scope = {"client": user["email"], "project_url": url, "environment": "staging", "signed_by": user["email"],
             "signed_on": today, "valid_until": today, "tests": ["two-user"], "allowed_hosts": [host],
             "max_requests": 200, "tables": [{"name": t["name"], "owner_column": t["owner_column"]} for t in tables]}
    log("api").info("two-user test start host=%s tables=%d", host, len(tables))
    try:
        live = live_test.run_two_user_test(scope, creds, ownership_token(user, url))
    except RuntimeError as error:
        raise ApiError(400, str(error)) from None
    log("api").info("two-user test done host=%s requests=%d findings=%d", host, len(live["requests"]), len(live["findings"]))
    result = {"intake": {"app_folder": url, "platform": "unknown", "backend": "Supabase", "files_scanned": 0},
              "findings": live["findings"], "live": live}
    note = ai.explain(result["findings"], auth.ai_settings(user["id"]))
    return save_live_report(user, result, text(body.get("name"), 60) or f"Two-user test {host.split('.')[0]}", note)


def get_report(user, report_id):
    doc = get_store().find_one("reports", {"id": report_id, "user_id": user["id"]})
    if not doc:
        raise ApiError(404, "Report not found.")
    return doc


# ---------- HTTP ----------

def same_site(origin, host):
    """True when the browser page and this API share one origin (or we are in dev, plain http)."""
    return not origin or origin.split("://", 1)[-1] == host


class Handler(BaseHTTPRequestHandler):
    server_version = "CheckAndShip"
    sys_version = ""          # do not advertise the Python version
    timeout = 60              # drop connections that go silent (slow-client attacks)

    def log_message(self, fmt, *args):
        pass   # we write our own access log line in dispatch(); never log request bodies

    def cors_headers(self):
        origin = (self.headers.get("Origin") or "").rstrip("/")
        if origin and origin in settings.frontend_urls:
            return {"Access-Control-Allow-Origin": origin, "Access-Control-Allow-Credentials": "true", "Vary": "Origin"}
        return {}

    def reply(self, status, body, ctype="application/json", headers=None):
        data = body if isinstance(body, bytes) else (json.dumps(body, default=str) if ctype == "application/json" else body).encode()
        self.status = status
        self.send_response(status)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8" if ctype.startswith(("text", "application/json")) else ctype)
        self.send_header("Content-Length", str(len(data)))
        cors = self.cors_headers() if self.path.startswith("/api/") else {}
        for key, value in {**SECURITY_HEADERS, **cors, **(headers or {})}.items():
            for one in value if isinstance(value, list) else [value]:   # a list = the same header several times
                self.send_header(key, one)
        if settings.is_prod:
            self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-store")   # never cache private data or reports
        self.end_headers()
        self.wfile.write(data)

    def session_cookie(self, token, max_age, origin=None):
        """dev (http): SameSite=Lax. prod: Secure always; SameSite=None when the frontend is on another origin.
        `origin` overrides the request's Origin (an OAuth callback is a redirect, so it has none)."""
        origin = (self.headers.get("Origin") or "").rstrip("/") if origin is None else origin.rstrip("/")
        if settings.is_prod:
            flags = "SameSite=Lax; Secure" if same_site(origin, self.headers.get("Host")) else "SameSite=None; Secure"
        else:
            flags = "SameSite=Lax"
        return {"Set-Cookie": f"{COOKIE}={token}; HttpOnly; {flags}; Path=/; Max-Age={max_age}"}

    def session_token(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        return cookie[COOKIE].value if COOKIE in cookie else ""

    def current_user(self):
        user = auth.get_user(auth.read_token(self.session_token()))
        if not user:
            raise ApiError(401, "Please log in.")
        self.user_id = user["id"]
        return user

    def body_length(self, limit):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ApiError(400, "Bad Content-Length.") from None
        if length < 0:
            raise ApiError(400, "Bad Content-Length.")
        if length > limit:
            raise ApiError(413, "Request too large.")
        return length

    def json_body(self):
        length = self.body_length(MAX_JSON)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            raise ApiError(400, "Invalid JSON.") from None
        if not isinstance(body, dict):
            raise ApiError(400, "Invalid JSON.")
        return body

    def check_same_origin(self):
        """Block cross-site requests (CSRF) unless Origin matches Host or FRONTEND_URL."""
        origin = (self.headers.get("Origin") or "").rstrip("/")
        if origin and not same_site(origin, self.headers.get("Host")) and origin not in settings.frontend_urls:
            raise ApiError(403, "Cross-site requests are not allowed.")

    def client_ip(self):
        # In prod we sit behind the host's proxy (Render, Railway, Fly...). The visitor can write anything at
        # the START of X-Forwarded-For; only the LAST entry is added by our proxy, so only that one is trusted.
        if settings.is_prod and self.headers.get("X-Forwarded-For"):
            return self.headers["X-Forwarded-For"].split(",")[-1].strip()
        return self.client_address[0]

    def handle_api(self, method, path, query):
        if method in ("POST", "DELETE"):
            self.check_same_origin()
        if method == "GET" and path == "/api/health":
            return self.reply(200, {"ok": True})
        if method == "GET" and path == "/api/auth/providers":
            return self.reply(200, oauth.enabled())
        if method == "GET" and (m := re.fullmatch(r"/api/auth/oauth/(google|github)/(start|callback)", path)):
            return oauth.handle(self, m.group(1), m.group(2), query)
        if method == "POST" and path in ("/api/auth/signup", "/api/auth/login"):
            rate_limit(self.client_ip(), "auth")
            body = self.json_body()
            if path.endswith("signup"):
                user = auth.signup(body.get("email"), body.get("password_proof"), body.get("accept_terms"))
            else:
                user = auth.login(body.get("email"), body.get("password_proof"), self.client_ip())
            self.user_id = user["id"]
            return self.reply(200, user, headers=self.session_cookie(auth.make_token(user["id"]), auth.SESSION_SECONDS))
        if method == "POST" and path == "/api/auth/logout":
            auth.end_session(self.session_token())
            return self.reply(200, {"ok": True}, headers=self.session_cookie("", 0))

        user = self.current_user()
        if method == "GET" and path == "/api/auth/me":
            return self.reply(200, user)
        if method == "POST" and path == "/api/auth/logout-all":
            auth.end_all_sessions(user["id"])
            return self.reply(200, {"ok": True}, headers=self.session_cookie("", 0))
        if method == "POST" and path == "/api/account/password":
            rate_limit(self.client_ip(), "auth")
            body = self.json_body()
            auth.set_password(user["id"], body.get("new_proof"), body.get("current_proof"))
            auth.end_all_sessions(user["id"])                      # other devices must log in with the new password
            return self.reply(200, auth.get_user(user["id"]),
                              headers=self.session_cookie(auth.make_token(user["id"]), auth.SESSION_SECONDS))
        if method == "POST" and path == "/api/account/disconnect":
            auth.disconnect(user["id"], text(self.json_body().get("provider")))
            return self.reply(200, auth.get_user(user["id"]))
        if method == "DELETE" and path == "/api/account":
            rate_limit(self.client_ip(), "auth")
            body = self.json_body()
            auth.delete_account(user["id"], body.get("password_proof"), body.get("confirm_email"))
            return self.reply(200, {"ok": True}, headers=self.session_cookie("", 0))
        if method == "GET" and path == "/api/ai/status":
            return self.reply(200, ai.server_ai_status())
        if method == "POST" and path == "/api/ai/key":
            # The key travels ONCE, here. It is checked with the provider, encrypted, and never sent back.
            rate_limit(user["id"], "ai_check")
            body = self.json_body()
            key = text(body.get("key"), 400)
            if not key:
                raise ApiError(400, "Paste your API key first.")
            provider = text(body.get("provider")) or ai.detect_provider(key)
            if not provider:
                return self.reply(200, {"provider": None, "providers": {k: v["name"] for k, v in ai.PROVIDERS.items()}})
            if provider not in ai.PROVIDERS:
                raise ApiError(400, "Unknown provider.")
            models = ai.list_models(provider, key)
            p = ai.PROVIDERS[provider]
            auth.save_ai_key(user["id"], provider, p["name"], models[0] if models else "", key, p.get("may_train"))
            return self.reply(200, {"provider": provider, "name": p["name"], "may_train": p.get("may_train"),
                                    "models": models, "user": auth.get_user(user["id"])})
        if method == "POST" and path == "/api/ai/model":
            saved = auth.ai_settings(user["id"])
            model = text(self.json_body().get("model"), 120)
            if not saved:
                raise ApiError(400, "Save an API key first.")
            if not ai.MODEL_ID.match(model) or ".." in model:
                raise ApiError(400, "That model name is not valid.")
            get_store().update("users", {"id": user["id"]}, {"ai_model": model})
            return self.reply(200, auth.get_user(user["id"]))
        if method == "DELETE" and path == "/api/ai/key":
            auth.clear_ai_key(user["id"])
            return self.reply(200, auth.get_user(user["id"]))
        if method == "GET" and path == "/api/github/repos":
            return self.reply(200, oauth.github_repos(user["id"]))
        if method == "POST" and path == "/api/uploads":
            try:
                length = self.body_length(MAX_ZIP)
            except ApiError as error:
                if error.status == 413:
                    raise ApiError(413, "The zip is bigger than 30 MB. Leave out node_modules and build folders.") from None
                raise
            if not length:
                raise ApiError(400, "The upload was empty.")
            rate_limit(user["id"], "upload")
            upload_id = uuid.uuid4().hex
            folder = UPLOADS / user["id"]
            folder.mkdir(parents=True, exist_ok=True)
            for old in UPLOADS.glob("*/*.zip"):       # anyone's uploads never scanned are removed after 1 hour
                try:
                    if time.time() - old.stat().st_mtime > 3600:
                        old.unlink(missing_ok=True)
                except OSError:
                    pass
            (folder / f"{upload_id}.zip").write_bytes(self.rfile.read(length))
            log("api").info("upload saved %.1fMB", length / 1e6)
            return self.reply(200, {"upload_id": upload_id})
        if method == "POST" and path == "/api/scans":
            return self.reply(202, start_scan(user, self.json_body()))
        if method == "GET" and path == "/api/scans":
            fields = ["id", "status", "created", "source", "report_id", "error"]
            return self.reply(200, get_store().find("scans", {"user_id": user["id"]}, fields)[:30])
        if m := re.fullmatch(r"/api/scans/([a-f0-9]{32})", path):
            scan = jobs.get_scan(m.group(1), user["id"])
            if not scan:
                raise ApiError(404, "Scan not found.")
            return self.reply(200, public_scan(scan))
        if m := re.fullmatch(r"/api/scans/([a-f0-9]{32})/trace", path):
            if not jobs.get_scan(m.group(1), user["id"]):
                raise ApiError(404, "Scan not found.")
            after = int((query.get("after") or ["0"])[0] or 0) if (query.get("after") or ["0"])[0].isdigit() else 0
            return self.reply(200, {"events": trace.read_events(m.group(1), after)})
        if method == "POST" and path == "/api/live/verify-sql":
            return self.reply(200, verify_sql(user, self.json_body()))
        if method == "POST" and path == "/api/live":
            return self.reply(200, run_live(user, self.json_body()))
        if method == "GET" and path == "/api/reports":
            fields = ["id", "name", "created", "headline", "counts", "scan_id"]
            return self.reply(200, get_store().find("reports", {"user_id": user["id"]}, fields))
        if m := re.fullmatch(r"/api/reports/([a-f0-9]{32})", path):
            if method == "DELETE":
                get_store().delete("reports", {"id": m.group(1), "user_id": user["id"]})
                return self.reply(200, {"ok": True})
            return self.reply(200, get_report(user, m.group(1)))
        if m := re.fullmatch(r"/api/reports/([a-f0-9]{32})/(report\.html|report\.md|video-script\.md|fix\.sql)", path):
            result = get_report(user, m.group(1))["result"]
            content, ctype = {"report.html": (report.to_html, "text/html"), "report.md": (report.to_markdown, "text/markdown"),
                              "video-script.md": (report.video_script, "text/markdown"),
                              "fix.sql": (lambda r: r.get("fix_sql") or "-- No fix needed.\n", "text/plain")}[m.group(2)]
            extra = {"Content-Security-Policy": REPORT_CSP} if m.group(2) == "report.html" else \
                {"Content-Disposition": f'attachment; filename="{m.group(2)}"'}
            return self.reply(200, content(result), ctype, extra)
        raise ApiError(404, "Not found.")

    def serve_frontend(self):
        """Serve the built React app (single-server deploys). Unknown paths get index.html."""
        if not DIST_DIR.is_dir():
            return self.reply(200, "Check&Ship API is running. The frontend is not built here: run it with "
                                   "`npm run dev` in app/frontend, or build it with `npm run build`.", "text/plain")
        target = (DIST_DIR / self.path.split("?")[0].lstrip("/")).resolve()
        if not target.is_relative_to(DIST_DIR.resolve()) or not target.is_file():
            target = DIST_DIR / "index.html"
        types = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml",
                 ".png": "image/png", ".ico": "image/x-icon", ".json": "application/json", ".woff2": "font/woff2"}
        self.reply(200, target.read_bytes(), types.get(target.suffix, "application/octet-stream"))

    def dispatch(self, method):
        started = time.time()
        self.status, self.user_id = 0, ""
        url = urlparse(self.path)
        if not url.path.startswith("/api/"):
            return self.serve_frontend() if method == "GET" else self.reply(404, {"error": "Not found."})
        try:
            self.handle_api(method, url.path, parse_qs(url.query))
        except ApiError as error:
            self.reply(error.status, {"error": str(error)})
        except (auth.AuthError, ai.AIError, IntakeError, PermissionError, oauth.OAuthError) as error:
            self.reply(400, {"error": str(error)})
        except Exception:   # a bug: full details in the log, never leaked to the user
            log("api").error("%s %s crashed:\n%s", method, url.path, traceback.format_exc())
            self.reply(500, {"error": "Something went wrong on our side. Please try again."})
        finally:
            quiet = method == "GET" and re.search(r"/api/scans/[a-f0-9]{32}(/trace)?$", url.path) and self.status == 200
            (log("api").debug if quiet else log("api").info)(
                "%s %s %s %dms%s", method, url.path, self.status, (time.time() - started) * 1000,
                f" user={self.user_id[:8]}" if self.user_id else "")

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def do_DELETE(self):
        self.dispatch("DELETE")

    def do_OPTIONS(self):
        if not self.path.startswith("/api/"):
            return self.reply(404, {"error": "Not found."})
        origin = (self.headers.get("Origin") or "").rstrip("/")
        if origin and origin not in settings.frontend_urls:
            return self.reply(403, {"error": "Cross-site requests are not allowed."})
        self.send_response(204)
        for key, value in {**SECURITY_HEADERS, **self.cors_headers(), "Content-Length": "0",
                           "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
                           "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Max-Age": "600"}.items():
            self.send_header(key, value)
        self.end_headers()


def serve(host, port):
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    log("app").info("Check&Ship API on http://%s:%s  (Ctrl+C to stop)", host, port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("app").info("stopped")
