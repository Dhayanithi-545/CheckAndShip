"""The web API for the Check&Ship SaaS, plus serving the built React app (frontend/dist).

Public:   POST /api/auth/signup | /api/auth/login | /api/auth/logout,  GET /api/auth/me
Logged in (session cookie):
  POST /api/ai/models        check a user's AI key, return provider + models
  POST /api/uploads          raw .zip body -> {upload_id}
  POST /api/scans            run checks (+ fix) on an upload or a public GitHub repo
  POST /api/live/verify-sql  SQL the user runs to prove they own a Supabase project
  POST /api/live             two-user test on that (staging) project
  GET  /api/reports, GET/DELETE /api/reports/<id>, GET /api/reports/<id>/<file>

Safety: users can only see their own reports; code is unpacked to a temp folder and deleted
after the scan; live tests only reach https://<ref>.supabase.co after an ownership check.
"""
import json
import os
import re
import shutil
import tempfile
import time
import traceback
import urllib.error
import urllib.request
import uuid
import zipfile
from datetime import date, datetime, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import ai
import audit
import auth
import live_test
import report
from db import DATA_DIR, get_store

DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
UPLOADS = DATA_DIR / "uploads"
MAX_ZIP = 30 * 1024 * 1024          # 30 MB compressed
MAX_UNZIPPED = 300 * 1024 * 1024    # 300 MB unpacked
MAX_JSON = 1024 * 1024
LIMITS = {"scan": 20, "live": 5, "upload": 30, "auth": 30}   # per user (auth: per IP) per hour
# Browser security headers. CSP: only our own scripts run; fonts from Google Fonts; no framing.
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
                               "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
                               "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}
REPORT_CSP = "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"   # report.html: no scripts at all
SUPABASE_URL = re.compile(r"^https://([a-z0-9-]{8,40})\.supabase\.co/?$")
GITHUB_URL = re.compile(r"^https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$")
COOKIE = "csh_session"
_usage = {}   # (user_id, kind) -> [timestamps]


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def rate_limit(who, kind):
    now = time.time()
    recent = [t for t in _usage.get((who, kind), []) if now - t < 3600]
    if len(recent) >= LIMITS[kind]:
        label = "login or sign-up attempts" if kind == "auth" else f"{kind}s"
        raise ApiError(429, f"Limit reached: {LIMITS[kind]} {label} per hour. Please wait a bit.")
    _usage[(who, kind)] = recent + [now]


# ---------- getting the code ----------

def unzip_safely(zip_path, dest):
    """Unpack a zip, refusing tricks: paths that escape the folder, zip bombs, huge file counts."""
    too_big = ApiError(400, "The zip is too big when unpacked. Leave out node_modules and build folders.")
    written = 0
    with zipfile.ZipFile(zip_path) as z:
        infos = z.infolist()
        if len(infos) > 20000 or sum(i.file_size for i in infos) > MAX_UNZIPPED:
            raise too_big
        for info in infos:
            target = (dest / info.filename).resolve()
            if not target.is_relative_to(dest.resolve()):
                raise ApiError(400, "The zip contains unsafe paths.")
            if info.is_dir() or audit.SKIP_DIRS & set(Path(info.filename).parts):
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as out:
                while chunk := src.read(1024 * 1024):   # count real bytes: never trust sizes the zip claims
                    written += len(chunk)
                    if written > MAX_UNZIPPED:
                        raise too_big
                    out.write(chunk)
    entries = [p for p in dest.iterdir()]
    return entries[0] if len(entries) == 1 and entries[0].is_dir() else dest   # GitHub zips have one top folder


def download_github(url, zip_path):
    m = GITHUB_URL.match(url.strip())
    if not m:
        raise ApiError(400, "Use a link like https://github.com/owner/repo")
    archive = f"https://codeload.github.com/{m.group(1)}/{m.group(2)}/zip/HEAD"
    try:
        with urllib.request.urlopen(archive, timeout=60) as response:
            data = response.read(MAX_ZIP + 1)
    except urllib.error.HTTPError:
        raise ApiError(400, "Repo not found or private. For a private repo, upload a zip instead.") from None
    if len(data) > MAX_ZIP:
        raise ApiError(400, "The repo is bigger than 30 MB. Upload a zip without build folders instead.")
    zip_path.write_bytes(data)


# ---------- jobs ----------

def save_report(user, result, name, ai_note):
    result["name"] = re.sub(r"[^\w .-]", "", name or "Untitled check")[:60] or "Untitled check"
    result["date"] = date.today().isoformat()
    result["ai_note"] = ai_note
    result["actions"] = report.actions(result["findings"], result.get("fix_file"))
    doc = {"id": uuid.uuid4().hex, "user_id": user["id"], "name": result["name"],
           "created": datetime.now(timezone.utc).isoformat(),
           "headline": report.headline(result["findings"], result.get("retested", False)),
           "counts": {s: sum(f["severity"] == s for f in result["findings"]) for s in audit.SEVERITIES},
           "result": result}
    get_store().insert("reports", doc)
    return doc


def run_scan(user, body):
    rate_limit(user["id"], "scan")
    source, mode = body.get("source") or {}, body.get("mode", "check")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=DATA_DIR))
    upload = UPLOADS / user["id"] / f"{re.sub(r'[^a-f0-9]', '', str(source.get('upload_id', '')))}.zip"
    try:
        if source.get("upload_id"):
            zip_path = upload
            if not zip_path.is_file():
                raise ApiError(400, "Upload not found. Please upload the zip again.")
            label = "uploaded zip"
        elif source.get("github_url"):
            zip_path = work / "repo.zip"
            download_github(source["github_url"], zip_path)
            label = source["github_url"].strip()
        else:
            raise ApiError(400, "Upload a zip or give a GitHub link.")
        (work / "code").mkdir()
        try:
            root = unzip_safely(zip_path, work / "code")
        except zipfile.BadZipFile:
            raise ApiError(400, "That file is not a valid zip.") from None
        result = audit.fix_and_recheck(root) if mode == "fix" else audit.run_static(root)
        result["intake"]["app_folder"] = label      # never show our server's folder names
        note = ai.explain(result["findings"], body.get("ai"))
        return save_report(user, result, body.get("name"), note)
    finally:
        shutil.rmtree(work, ignore_errors=True)     # we do not keep users' code
        upload.unlink(missing_ok=True)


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
    url = (body.get("project_url") or "").strip().rstrip("/")
    if not SUPABASE_URL.match(url):
        raise ApiError(400, "Only Supabase project URLs (https://<ref>.supabase.co) can be tested.")
    if not (body.get("confirm_staging") and body.get("confirm_owner")):
        raise ApiError(400, "Please confirm this is a staging project that you own or may test.")
    tables = body.get("tables") or []
    if not 1 <= len(tables) <= 20 or not all(re.fullmatch(r"\w{1,63}", t.get("name", "")) and
                                             re.fullmatch(r"\w{1,63}", t.get("owner_column", "")) for t in tables):
        raise ApiError(400, "Add 1 to 20 tables, each with a name and the column that holds the owner's user id.")
    a, b = body.get("user_a") or {}, body.get("user_b") or {}
    creds = {"anon_key": body.get("anon_key", ""), "a_email": a.get("email", ""), "a_password": a.get("password", ""),
             "b_email": b.get("email", ""), "b_password": b.get("password", "")}
    if not all(creds.values()):
        raise ApiError(400, "Fill in the public key and both test users.")
    rate_limit(user["id"], "live")
    host = url.removeprefix("https://")
    today = date.today().isoformat()
    scope = {"client": user["email"], "project_url": url, "environment": "staging", "signed_by": user["email"],
             "signed_on": today, "valid_until": today, "tests": ["two-user"], "allowed_hosts": [host],
             "max_requests": 200, "tables": [{"name": t["name"], "owner_column": t["owner_column"]} for t in tables]}
    try:
        live = live_test.run_two_user_test(scope, creds, ownership_token(user, url))
    except RuntimeError as error:
        raise ApiError(400, str(error)) from None
    result = {"intake": {"app_folder": url, "platform": "unknown", "backend": "Supabase", "files_scanned": 0},
              "findings": live["findings"], "live": live}
    note = ai.explain(result["findings"], body.get("ai"))
    return save_report(user, result, body.get("name") or f"Two-user test {host.split('.')[0]}", note)


def get_report(user, report_id):
    doc = get_store().find_one("reports", {"id": report_id, "user_id": user["id"]})
    if not doc:
        raise ApiError(404, "Report not found.")
    return doc


def allowed_origins():
    """Allowed frontend origins from FRONTEND_URL (comma-separated, e.g. http://localhost:5173)."""
    raw = os.environ.get("FRONTEND_URL", "")
    return {o.strip().rstrip("/") for o in raw.split(",") if o.strip()}


def cookie_samesite():
    value = os.environ.get("COOKIE_SAMESITE", "Strict").strip().capitalize()
    return value if value in ("Strict", "Lax", "None") else "Strict"


# ---------- HTTP ----------

class Handler(BaseHTTPRequestHandler):
    server_version = "CheckAndShip"
    sys_version = ""          # do not advertise the Python version
    cookie_secure = False
    trust_proxy = False
    timeout = 60              # drop connections that go silent (slow-client attacks)

    def log_message(self, fmt, *args):
        pass   # keep the console quiet; never log request bodies (they can hold passwords and keys)

    def cors_headers(self):
        origin = (self.headers.get("Origin") or "").rstrip("/")
        if origin and origin in allowed_origins():
            return {
                "Access-Control-Allow-Origin": origin,
                "Access-Control-Allow-Credentials": "true",
                "Vary": "Origin",
            }
        return {}

    def reply(self, status, body, ctype="application/json", headers=None):
        data = body if isinstance(body, bytes) else (json.dumps(body) if ctype == "application/json" else body).encode()
        self.send_response(status)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8" if ctype.startswith(("text", "application/json")) else ctype)
        self.send_header("Content-Length", str(len(data)))
        cors = self.cors_headers() if self.path.startswith("/api/") else {}
        for key, value in {**SECURITY_HEADERS, **cors, **(headers or {})}.items():
            self.send_header(key, value)
        if self.cookie_secure:
            self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-store")   # never cache private data or reports
        self.end_headers()
        self.wfile.write(data)

    def session_cookie(self, token, max_age):
        samesite = cookie_samesite()
        secure = "; Secure" if (self.cookie_secure or samesite == "None") else ""
        return {"Set-Cookie": f"{COOKIE}={token}; HttpOnly; SameSite={samesite}; Path=/; Max-Age={max_age}{secure}"}

    def session_token(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        return cookie[COOKIE].value if COOKIE in cookie else ""

    def current_user(self):
        user = auth.get_user(auth.read_token(self.session_token()))
        if not user:
            raise ApiError(401, "Please log in.")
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
        if not origin:
            return
        same_host = origin.split("://", 1)[-1] == self.headers.get("Host")
        if not same_host and origin not in allowed_origins():
            raise ApiError(403, "Cross-site requests are not allowed.")

    def client_ip(self):
        # Behind a reverse proxy, set TRUST_PROXY=true so the real visitor IP is used for rate limits.
        if self.trust_proxy and self.headers.get("X-Forwarded-For"):
            return self.headers["X-Forwarded-For"].split(",")[0].strip()
        return self.client_address[0]

    def handle_api(self, method):
        path = self.path.split("?")[0]
        if method in ("POST", "DELETE"):
            self.check_same_origin()
        if method == "POST" and path in ("/api/auth/signup", "/api/auth/login"):
            rate_limit(self.client_ip(), "auth")
            body = self.json_body()
            if path.endswith("signup"):
                user = auth.signup(body.get("email"), body.get("password"), body.get("accept_terms"))
            else:
                user = auth.login(body.get("email"), body.get("password"))
            return self.reply(200, user, headers=self.session_cookie(auth.make_token(user["id"]), auth.SESSION_SECONDS))
        if method == "POST" and path == "/api/auth/logout":
            auth.end_session(self.session_token())
            return self.reply(200, {"ok": True}, headers=self.session_cookie("", 0))

        user = self.current_user()
        if method == "GET" and path == "/api/auth/me":
            return self.reply(200, user)
        if method == "GET" and path == "/api/ai/status":
            return self.reply(200, ai.server_ai_status())
        if method == "DELETE" and path == "/api/account":
            auth.delete_account(user["id"], self.json_body().get("password"))
            return self.reply(200, {"ok": True}, headers=self.session_cookie("", 0))
        if method == "POST" and path == "/api/ai/models":
            body = self.json_body()
            key = (body.get("key") or "").strip()
            provider = body.get("provider") or ai.detect_provider(key)
            if not provider:
                return self.reply(200, {"provider": None, "providers": {k: v["name"] for k, v in ai.PROVIDERS.items()}})
            p = ai.PROVIDERS.get(provider) or {}
            return self.reply(200, {"provider": provider, "name": p.get("name"), "may_train": p.get("may_train"),
                                    "models": ai.list_models(provider, key)})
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
            for old in folder.glob("*.zip"):          # uploads that were never scanned are removed after 1 hour
                if time.time() - old.stat().st_mtime > 3600:
                    old.unlink(missing_ok=True)
            (folder / f"{upload_id}.zip").write_bytes(self.rfile.read(length))
            return self.reply(200, {"upload_id": upload_id})
        if method == "POST" and path == "/api/scans":
            return self.reply(200, run_scan(user, self.json_body()))
        if method == "POST" and path == "/api/live/verify-sql":
            return self.reply(200, verify_sql(user, self.json_body()))
        if method == "POST" and path == "/api/live":
            return self.reply(200, run_live(user, self.json_body()))
        if method == "GET" and path == "/api/reports":
            fields = ["id", "name", "created", "headline", "counts"]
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
        """Serve the built React app. Unknown paths get index.html so client-side pages work."""
        if not DIST.is_dir():
            return self.reply(200, "Frontend not built yet. Run: cd app/frontend && npm install && npm run build "
                                   "(or use `npm run dev` while developing).", "text/plain")
        target = (DIST / self.path.split("?")[0].lstrip("/")).resolve()
        if not target.is_relative_to(DIST.resolve()) or not target.is_file():
            target = DIST / "index.html"
        types = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml",
                 ".png": "image/png", ".ico": "image/x-icon", ".json": "application/json", ".woff2": "font/woff2"}
        self.reply(200, target.read_bytes(), types.get(target.suffix, "application/octet-stream"))

    def dispatch(self, method):
        if not self.path.startswith("/api/"):
            return self.serve_frontend() if method == "GET" else self.reply(404, {"error": "Not found."})
        try:
            self.handle_api(method)
        except ApiError as error:
            self.reply(error.status, {"error": str(error)})
        except (auth.AuthError, ai.AIError, PermissionError, FileNotFoundError) as error:
            self.reply(400, {"error": str(error)})
        except Exception:   # a bug: show it in the server console, but never leak details to the user
            traceback.print_exc()
            self.reply(500, {"error": "Something went wrong on our side. Please try again."})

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
        if origin and origin not in allowed_origins():
            return self.reply(403, {"error": "Cross-site requests are not allowed."})
        self.send_response(204)
        for key, value in {
            **SECURITY_HEADERS,
            **self.cors_headers(),
            "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Max-Age": "600",
        }.items():
            self.send_header(key, value)
        self.end_headers()


def serve(host="127.0.0.1", port=8000, secure_cookie=False, trust_proxy=False):
    Handler.cookie_secure = secure_cookie
    Handler.trust_proxy = trust_proxy
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Check&Ship running on http://{host}:{port}   (Ctrl+C to stop)")
    server.serve_forever()
