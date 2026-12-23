"""Accounts and sessions: sign up, log in (password or Google/GitHub), log out, delete account.

Security choices (each one is on purpose):
- The browser never sends the password. It sends a *password proof*: PBKDF2-SHA256 of the password,
  salted with the email, 100 000 rounds (WebCrypto, see frontend lib/passwordProof.js). The network
  tab, HAR files and logging proxies see 64 hex characters, never the real password.
- The server hashes the proof again (PBKDF2-SHA256, 600 000 rounds, random salt) before storing it.
- A session is a random 256-bit token in an HttpOnly cookie. The database keeps only its SHA-256
  hash. Logging out deletes it; "log out everywhere" deletes all of a user's sessions.
- Login takes the same time whether or not the email exists.
- 5 wrong passwords from one IP for one email lock that pair for 5 minutes (a stranger cannot lock
  you out from their own IP). The counter map is pruned so it cannot grow forever.
- Google/GitHub accounts are found by the provider's own id; an email is trusted only when the
  provider says it is verified.
"""
import hashlib
import hmac
import os
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

import config
import secretbox
from db import get_store

SESSION_SECONDS = 7 * 24 * 3600
ITERATIONS = 600_000
SCHEME = "pbkdf2_sha256_proof"          # hash of the browser's password proof (current)
LEGACY = "pbkdf2_sha256"                # hash of a raw password (accounts made before 2026-12-23)
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,63}$")
PROOF = re.compile(r"^[0-9a-f]{64}$")
LOCK_AFTER, LOCK_SECONDS = 5, 300
_failures = {}   # (ip, email) -> (count, first_failure_time)


class AuthError(Exception):
    pass


# ---------- keys and hashing ----------

def secret_key():
    """SECRET_KEY from .env, or a random one saved once in app/data/secret.key (owner-only file)."""
    if key := config.settings.secret_key:
        return key.encode()
    path = config.DATA_DIR / "secret.key"
    if not path.exists():
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32), encoding="utf-8")
        try:
            os.chmod(path, 0o600)   # on Linux: only our user can read it (no effect on Windows)
        except OSError:
            pass
    return path.read_text(encoding="utf-8").strip().encode()


def sign(text):
    return hmac.new(secret_key(), text.encode(), hashlib.sha256).hexdigest()


def _pbkdf2(secret, salt, iterations):
    return hashlib.pbkdf2_hmac("sha256", secret.encode(), salt.encode(), iterations).hex()


def hash_proof(proof):
    salt = secrets.token_hex(16)
    return f"{SCHEME}${ITERATIONS}${salt}${_pbkdf2(proof, salt, ITERATIONS)}"


def verify_proof(proof, stored):
    """True when `proof` matches a current-scheme hash. Legacy hashes never match a proof."""
    try:
        scheme, iterations, salt, digest = stored.split("$")
    except (AttributeError, ValueError):
        scheme, iterations, salt, digest = SCHEME, ITERATIONS, "x", "y"
    check = _pbkdf2(proof, salt, int(iterations))
    return hmac.compare_digest(check, digest) and scheme == SCHEME


_DUMMY_HASH = None


def _dummy_hash():
    global _DUMMY_HASH
    _DUMMY_HASH = _DUMMY_HASH or hash_proof(secrets.token_hex(32))
    return _DUMMY_HASH


def clean_proof(value):
    """A proof is exactly 64 lowercase hex characters. Anything else (a raw password, a number) is refused."""
    if not isinstance(value, str) or not PROOF.match(value):
        raise AuthError("Please update the page (Ctrl+F5): this app no longer accepts plain passwords.")
    return value


def clean_email(value):
    email = value.strip().lower() if isinstance(value, str) else ""
    if not EMAIL.match(email):
        raise AuthError("Please enter a valid email.")
    return email


# ---------- sessions ----------

def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def make_token(user_id):
    """Create a session and return its token (only the user's browser ever sees it, in a cookie)."""
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    get_store().insert("sessions", {"id": _token_hash(token), "user_id": user_id, "created": now,
                                    "expires": now + SESSION_SECONDS,
                                    "expires_at": datetime.now(timezone.utc) + timedelta(seconds=SESSION_SECONDS)})
    return token


def read_token(token):
    """Return the user id for a live session, else None. Expired sessions are deleted on sight."""
    if not isinstance(token, str) or not token or len(token) > 100:
        return None
    store = get_store()
    session = store.find_one("sessions", {"id": _token_hash(token)})
    if not session:
        return None
    if session["expires"] < time.time():
        store.delete("sessions", {"id": session["id"]})
        return None
    return session["user_id"]


def end_session(token):
    if isinstance(token, str) and token:
        get_store().delete("sessions", {"id": _token_hash(token)})


def end_all_sessions(user_id):
    """Log out on every device (e.g. after a lost laptop or a password change)."""
    return get_store().delete("sessions", {"user_id": user_id})


# ---------- users ----------

def public(user):
    """Everything the browser may know about an account. No hashes, no tokens, no secrets."""
    providers = [p for p in ("google", "github") if user.get(f"{p}_id")]
    return {"id": user["id"], "email": user["email"], "created": user["created"],
            "name": user.get("name") or "", "providers": providers,
            "has_password": str(user.get("password") or "").startswith(SCHEME + "$"),
            "github_login": user.get("github_login") or "",
            "ai_key": {"provider": user.get("ai_provider"), "model": user.get("ai_model"),
                       "hint": user.get("ai_hint"), "name": user.get("ai_provider_name"),
                       "may_train": bool(user.get("ai_may_train"))}
            if user.get("ai_key") else None}


def _new_user(email, **fields):
    now = datetime.now(timezone.utc).isoformat()
    user = {"id": uuid.uuid4().hex, "email": email, "created": now, "accepted_terms_at": now, **fields}
    get_store().insert("users", user)
    return user


def signup(email, proof, accepted_terms):
    email = clean_email(email)
    proof = clean_proof(proof)
    if accepted_terms is not True:
        raise AuthError("Please accept the terms: you may only check apps you own or have written permission to test.")
    if get_store().find_one("users", {"email": email}):
        # Known limit: this tells a visitor the email has an account. Fixing it needs email verification.
        raise AuthError("An account with this email already exists. Log in instead.")
    return public(_new_user(email, password=hash_proof(proof)))


def _prune_failures(now):
    if len(_failures) > 5000:
        for key in [k for k, (_, first) in _failures.items() if now - first >= LOCK_SECONDS]:
            _failures.pop(key, None)


def login(email, proof, ip="?"):
    email = email.strip().lower()[:256] if isinstance(email, str) else ""
    proof = proof if isinstance(proof, str) and PROOF.match(proof) else "0" * 64
    now = time.time()
    _prune_failures(now)
    key = (ip, email)
    count, first = _failures.get(key, (0, now))
    if now - first >= LOCK_SECONDS:
        count, first = 0, now
    if count >= LOCK_AFTER:
        raise AuthError("Too many wrong passwords. Try again in 5 minutes.")
    user = get_store().find_one("users", {"email": email})
    stored = str(user.get("password") or "") if user else ""
    ok = verify_proof(proof, stored if stored.startswith(SCHEME + "$") else _dummy_hash())   # same work either way
    if user and ok:
        _failures.pop(key, None)
        return public(user)
    _failures[key] = (count + 1, first)
    if user and stored.startswith(LEGACY + "$"):
        raise AuthError("This account was made before our password upgrade. Continue with Google or GitHub using "
                        "this email, then set a new password in Settings.")
    if user and not stored:
        raise AuthError("This account uses Google or GitHub to sign in. Use the button above.")
    raise AuthError("Wrong email or password.")


def get_user(user_id):
    user = get_store().find_one("users", {"id": user_id}) if user_id else None
    return public(user) if user else None


def get_user_doc(user_id):
    return get_store().find_one("users", {"id": user_id}) if user_id else None


def set_password(user_id, new_proof, current_proof=None):
    """Add or change a password. Changing one needs the current proof; then every other device is logged out."""
    user = get_user_doc(user_id)
    new_proof = clean_proof(new_proof)
    if str(user.get("password") or "").startswith(SCHEME + "$"):
        if not isinstance(current_proof, str) or not verify_proof(current_proof, user["password"]):
            raise AuthError("Your current password is wrong.")
    get_store().update("users", {"id": user_id}, {"password": hash_proof(new_proof)})


def delete_account(user_id, proof=None, confirm_email=None):
    """Delete the user and EVERYTHING of theirs: reports, scans, traces, uploads, sessions, saved secrets.

    Accounts with a password confirm with it; Google/GitHub-only accounts confirm by typing their email.
    """
    store = get_store()
    user = store.find_one("users", {"id": user_id})
    if not user:
        raise AuthError("Account not found.")
    if str(user.get("password") or "").startswith(SCHEME + "$"):
        if not isinstance(proof, str) or not verify_proof(proof, user["password"]):
            raise AuthError("Wrong password.")
    elif not isinstance(confirm_email, str) or confirm_email.strip().lower() != user["email"]:
        raise AuthError("Type your email to confirm.")
    for scan in store.find("scans", {"user_id": user_id}, ["id"]):
        store.delete("traces", {"scan_id": scan["id"]})
    store.delete("scans", {"user_id": user_id})
    store.delete("reports", {"user_id": user_id})
    store.delete("sessions", {"user_id": user_id})
    store.delete("users", {"id": user_id})
    import shutil
    shutil.rmtree(config.DATA_DIR / "uploads" / user_id, ignore_errors=True)


# ---------- Google / GitHub accounts ----------

def oauth_user(provider, profile, mode, current_user_id=None, accepted_terms=False):
    """Find, link or create the account for a verified Google/GitHub profile. Returns the user document.

    profile = {"id", "email", "email_verified", "name", "login"?, "token"?}
    mode: "login" (from the log-in page), "signup" (terms ticked), "link" (logged in: connect GitHub).
    """
    store = get_store()
    field = f"{provider}_id"
    pid = str(profile["id"])
    owner = store.find_one("users", {field: pid})
    extra = {field: pid}
    if provider == "github":
        extra["github_login"] = profile.get("login") or ""
        if profile.get("token"):
            extra["github_token"] = secretbox.seal(profile["token"], "github-token")

    if mode == "link":
        if owner and owner["id"] != current_user_id:
            raise AuthError(f"That {provider.title()} account is already connected to another Check&Ship account.")
        store.update("users", {"id": current_user_id}, extra)
        return store.find_one("users", {"id": current_user_id})

    if owner:
        store.update("users", {"id": owner["id"]}, extra)   # refresh login name / token
        return store.find_one("users", {"id": owner["id"]})

    email = (profile.get("email") or "").strip().lower()
    if not email or not profile.get("email_verified") or not EMAIL.match(email):
        raise AuthError(f"Your {provider.title()} account has no verified email. Add one there, or sign up with email.")
    by_email = store.find_one("users", {"email": email})
    if by_email:
        store.update("users", {"id": by_email["id"]}, extra)   # same verified email: link to the existing account
        return store.find_one("users", {"id": by_email["id"]})
    if mode != "signup" or not accepted_terms:
        raise AuthError("No Check&Ship account uses that email yet. Create one on the sign-up page.")
    return _new_user(email, name=(profile.get("name") or "")[:80], **extra)


def github_token(user_id):
    """The user's GitHub token, decrypted, for server-side calls only. None if not connected."""
    user = get_user_doc(user_id)
    return secretbox.open_(user.get("github_token"), "github-token") if user else None


def disconnect(user_id, provider):
    user = get_user_doc(user_id)
    if provider not in ("google", "github") or not user:
        raise AuthError("Unknown provider.")
    others = [p for p in ("google", "github") if p != provider and user.get(f"{p}_id")]
    if not others and not str(user.get("password") or "").startswith(SCHEME + "$"):
        raise AuthError("Set a password first, or you would have no way to log in.")
    changes = {f"{provider}_id": None}
    if provider == "github":
        changes.update(github_login=None, github_token=None)
    get_store().update("users", {"id": user_id}, changes)


# ---------- saved AI key (encrypted; the browser only ever sees a hint) ----------

def save_ai_key(user_id, provider, provider_name, model, key, may_train=False):
    get_store().update("users", {"id": user_id}, {
        "ai_key": secretbox.seal(key, "ai-key"), "ai_provider": provider, "ai_provider_name": provider_name,
        "ai_model": model, "ai_hint": secretbox.hint(key), "ai_may_train": bool(may_train)})


def clear_ai_key(user_id):
    get_store().update("users", {"id": user_id}, {"ai_key": None, "ai_provider": None, "ai_provider_name": None,
                                                  "ai_model": None, "ai_hint": None, "ai_may_train": None})


def ai_settings(user_id):
    """{provider, key, model} for server-side use, or None. Never sent to the browser."""
    user = get_user_doc(user_id)
    key = secretbox.open_(user.get("ai_key"), "ai-key") if user and user.get("ai_key") else None
    return {"provider": user["ai_provider"], "key": key, "model": user["ai_model"]} if key else None
