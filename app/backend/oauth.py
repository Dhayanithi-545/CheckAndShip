"""Continue with Google / Continue with GitHub, and the GitHub repo list.

The flow (OAuth 2.0 authorization code + PKCE, all on the server):
  1. /api/auth/oauth/<provider>/start   makes `state` + a PKCE verifier, keeps them in a signed HttpOnly
     cookie for 10 minutes, and sends the browser to Google/GitHub.
  2. The provider sends the browser back to /api/auth/oauth/<provider>/callback?code=...&state=...
  3. We check `state` against the cookie (stops login-CSRF), swap the one-time code for a token using our
     client secret + the PKCE verifier (server to server; the browser never sees the secret or the token),
     read the verified profile, then find / link / create the account (auth.oauth_user).
  4. We set our normal session cookie and send the browser to the app. No token is ever put in a URL.

Google: we only need the profile; its token is thrown away. GitHub: its token (scopes read:user and
user:email, which can see public repos only) is kept ENCRYPTED (secretbox) to list the user's public
repos on the New check page. Credentials live in app/backend/.env (see .env.example).
"""
import base64
import hashlib
import hmac
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

import auth
from config import settings
from logs import log

COOKIE = "csh_oauth"
STATE_SECONDS = 600
TIMEOUT = 15
PROVIDERS = {
    "google": {
        "authorize": "https://accounts.google.com/o/oauth2/v2/auth",
        "token": "https://oauth2.googleapis.com/token",
        "scope": "openid email profile",
    },
    "github": {
        "authorize": "https://github.com/login/oauth/authorize",
        "token": "https://github.com/login/oauth/access_token",
        "scope": "read:user user:email",
    },
}
GITHUB_API = "https://api.github.com"
GITHUB_HEADERS = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                  "User-Agent": "CheckAndShip"}


class OAuthError(Exception):
    pass


def credentials(provider):
    return {"google": (settings.google_client_id, settings.google_client_secret),
            "github": (settings.github_client_id, settings.github_client_secret)}[provider]


def enabled():
    """Which buttons the sign-in page may show (both values set). Never includes the values."""
    return {p: all(credentials(p)) for p in PROVIDERS}


def callback_url(provider):
    return f"{settings.redirect_base}/api/auth/oauth/{provider}/callback"


def app_url(fragment):
    base = settings.frontend_urls[0] if settings.frontend_urls else ""
    return f"{base}/#{fragment}"


# ---------- the signed, short-lived state cookie ----------

def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def pack_state(data):
    body = _b64(json.dumps(data, separators=(",", ":")).encode())
    return f"{body}.{auth.sign('oauth|' + body)}"


def unpack_state(value):
    try:
        body, signature = (value or "").rsplit(".", 1)
        if not hmac.compare_digest(signature, auth.sign("oauth|" + body)):
            return None
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return data if data.get("exp", 0) > time.time() else None
    except (ValueError, TypeError):
        return None


def state_cookie(value, max_age):
    # SameSite=Lax: the browser must send it back on the provider's top-level redirect to our callback.
    secure = "; Secure" if settings.is_prod else ""
    return f"{COOKIE}={value}; HttpOnly; SameSite=Lax; Path=/api/auth/oauth{secure}; Max-Age={max_age}"


# ---------- small HTTP helpers (fixed hosts only) ----------

def _request(url, data=None, headers=None):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers={"Accept": "application/json", **(headers or {})},
                                 method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
            return res.status, json.loads(res.read(1_000_000) or b"null")
    except urllib.error.HTTPError as error:
        try:
            payload = json.loads(error.read(100_000) or b"null")
        except ValueError:
            payload = None
        error.close()
        return error.code, payload
    except (urllib.error.URLError, TimeoutError, ValueError):
        raise OAuthError("Could not reach the sign-in provider. Please try again.") from None


def exchange_code(provider, code, verifier):
    client_id, client_secret = credentials(provider)
    status, data = _request(PROVIDERS[provider]["token"], {
        "client_id": client_id, "client_secret": client_secret, "code": code, "code_verifier": verifier,
        "redirect_uri": callback_url(provider), "grant_type": "authorization_code"})
    token = (data or {}).get("access_token") if isinstance(data, dict) else None
    if status != 200 or not token:
        log("auth").warning("oauth %s code exchange failed status=%s error=%s", provider, status,
                            (data or {}).get("error") if isinstance(data, dict) else "?")
        raise OAuthError("The sign-in provider did not accept the request. Please try again.")
    return token


def fetch_profile(provider, token):
    bearer = {"Authorization": f"Bearer {token}"}
    if provider == "google":
        status, data = _request("https://openidconnect.googleapis.com/v1/userinfo", headers=bearer)
        if status != 200 or not isinstance(data, dict) or not data.get("sub"):
            raise OAuthError("Could not read your Google profile.")
        return {"id": data["sub"], "email": data.get("email"), "email_verified": data.get("email_verified") is True,
                "name": data.get("name") or ""}
    headers = {**GITHUB_HEADERS, **bearer}
    status, data = _request(f"{GITHUB_API}/user", headers=headers)
    if status != 200 or not isinstance(data, dict) or not data.get("id"):
        raise OAuthError("Could not read your GitHub profile.")
    status, emails = _request(f"{GITHUB_API}/user/emails", headers=headers)
    primary = next((e for e in emails if isinstance(e, dict) and e.get("primary") and e.get("verified")), None) \
        if status == 200 and isinstance(emails, list) else None
    return {"id": data["id"], "login": data.get("login") or "", "name": data.get("name") or "",
            "email": primary["email"] if primary else None, "email_verified": bool(primary), "token": token}


# ---------- the two routes ----------

def handle(handler, provider, step, query):
    from server import ApiError, rate_limit   # late import: server imports this module
    if not enabled()[provider]:
        raise ApiError(404, f"{provider.title()} sign-in is not set up on this server yet.")
    rate_limit(handler.client_ip(), "oauth")
    one = lambda name: (query.get(name) or [""])[0]
    if step == "start":
        return start(handler, provider, one("mode"), one("terms") == "1")
    return callback(handler, provider, one("code"), one("state"), one("error"))


def redirect(handler, location, cookies):
    handler.reply(302, b"", "text/plain", {"Location": location, "Set-Cookie": cookies})


def start(handler, provider, mode, accepted_terms):
    mode = mode if mode in ("login", "signup", "link") else "login"
    user_id = None
    if mode == "link":
        user_id = auth.read_token(handler.session_token())
        if not user_id:
            return redirect(handler, app_url("/login"), [state_cookie("", 0)])
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    challenge = _b64(hashlib.sha256(verifier.encode()).digest())
    cookie = pack_state({"p": provider, "s": state, "v": verifier, "m": mode, "t": accepted_terms,
                         "u": user_id, "exp": int(time.time()) + STATE_SECONDS})
    params = {"client_id": credentials(provider)[0], "redirect_uri": callback_url(provider), "response_type": "code",
              "scope": PROVIDERS[provider]["scope"], "state": state,
              "code_challenge": challenge, "code_challenge_method": "S256"}
    if provider == "google":
        params["prompt"] = "select_account"
    log("auth").info("oauth %s start mode=%s", provider, mode)
    return redirect(handler, f"{PROVIDERS[provider]['authorize']}?{urllib.parse.urlencode(params)}",
                    [state_cookie(cookie, STATE_SECONDS)])


def callback(handler, provider, code, state, error):
    from http.cookies import SimpleCookie
    jar = SimpleCookie(handler.headers.get("Cookie", ""))
    saved = unpack_state(jar[COOKIE].value if COOKIE in jar else "")
    mode = (saved or {}).get("m", "login")
    back = "/app/settings" if mode == "link" else ("/signup" if mode == "signup" else "/login")
    clear = state_cookie("", 0)

    def fail(message):
        log("auth").info("oauth %s %s failed: %s", provider, mode, message)
        return redirect(handler, app_url(f"{back}?oauth_error={urllib.parse.quote(message)}"), [clear])

    if error:
        return fail("Sign-in was cancelled." if error == "access_denied" else "The provider refused the sign-in.")
    if not saved or saved.get("p") != provider or not isinstance(state, str) or \
            not hmac.compare_digest(saved.get("s", ""), state):
        return fail("This sign-in link expired or did not come from this browser. Please try again.")
    if not code or len(code) > 512:
        return fail("The provider sent no sign-in code. Please try again.")
    if mode == "link" and auth.read_token(handler.session_token()) != saved.get("u"):
        return fail("Please log in again, then connect GitHub.")
    try:
        token = exchange_code(provider, code, saved["v"])
        profile = fetch_profile(provider, token)
        user = auth.oauth_user(provider, profile, mode, saved.get("u"), saved.get("t") is True)
    except (OAuthError, auth.AuthError) as problem:
        return fail(str(problem))
    handler.user_id = user["id"]
    log("auth").info("oauth %s %s ok", provider, mode)
    if mode == "link":
        return redirect(handler, app_url("/app/settings?connected=github"), [clear])
    session = handler.session_cookie(auth.make_token(user["id"]), auth.SESSION_SECONDS,
                                     origin=settings.frontend_urls[0] if settings.frontend_urls else "")
    return redirect(handler, app_url("/app/new"), [clear, session["Set-Cookie"]])


# ---------- the user's public GitHub repos ----------

def github_repos(user_id):
    from server import rate_limit
    rate_limit(user_id, "repos")
    token = auth.github_token(user_id)
    if not token:
        return {"connected": False, "repos": []}
    status, data = _request(f"{GITHUB_API}/user/repos?visibility=public&affiliation=owner,collaborator,"
                            f"organization_member&sort=updated&per_page=100",
                            headers={**GITHUB_HEADERS, "Authorization": f"Bearer {token}"})
    if status == 401:   # the user revoked us on GitHub: forget the dead token
        auth.get_store().update("users", {"id": user_id}, {"github_token": None})
        raise auth.AuthError("GitHub access has expired. Connect GitHub again in Settings.")
    if status != 200 or not isinstance(data, list):
        raise auth.AuthError("GitHub did not answer. Please try again in a minute.")
    repos = [{"full_name": r.get("full_name"), "name": r.get("name"), "description": (r.get("description") or "")[:200],
              "url": r.get("html_url"), "branch": r.get("default_branch"), "language": r.get("language"),
              "updated": r.get("pushed_at") or r.get("updated_at"), "stars": r.get("stargazers_count", 0),
              "fork": bool(r.get("fork")), "archived": bool(r.get("archived"))}
             for r in data if isinstance(r, dict) and not r.get("private")]
    return {"connected": True, "login": auth.get_user_doc(user_id).get("github_login"), "repos": repos}
