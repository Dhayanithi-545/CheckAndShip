"""Accounts and sessions: sign up, log in, log out, delete account.

Security choices (each one is on purpose):
- Passwords are stored only as PBKDF2-SHA256 hashes (Python stdlib), never as plain text.
- A session is a random 256-bit token. The database keeps only its SHA-256 hash, so a database
  leak does not leak live sessions. Logging out deletes the session for real.
- Login takes the same time whether or not the email exists (no "which emails have accounts" leak).
- After 5 wrong passwords for an email, that email is locked for 5 minutes.
- Passwords are capped at 128 characters so nobody can make the server hash huge strings.
"""
import hashlib
import hmac
import os
import re
import secrets
import time
import uuid
from datetime import datetime, timezone

import config
from db import get_store

SESSION_SECONDS = 7 * 24 * 3600
ITERATIONS = 600_000
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,63}$")
_failures = {}   # email -> (count, first_failure_time)


class AuthError(Exception):
    pass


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


def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITERATIONS).hex()
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest}"


def verify_password(password, stored):
    _, iterations, salt, digest = stored.split("$")
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations)).hex()
    return hmac.compare_digest(check, digest)


_DUMMY_HASH = None


def _dummy_hash():
    global _DUMMY_HASH
    _DUMMY_HASH = _DUMMY_HASH or hash_password(secrets.token_hex(8))
    return _DUMMY_HASH


def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def make_token(user_id):
    """Create a session and return its token (only the user's browser ever sees the token)."""
    token = secrets.token_urlsafe(32)
    get_store().insert("sessions", {"id": _token_hash(token), "user_id": user_id,
                                    "expires": int(time.time()) + SESSION_SECONDS})
    return token


def read_token(token):
    """Return the user id for a live session, else None."""
    if not token or len(token) > 100:
        return None
    session = get_store().find_one("sessions", {"id": _token_hash(token)})
    if not session or session["expires"] < time.time():
        return None
    return session["user_id"]


def end_session(token):
    if token:
        get_store().delete("sessions", {"id": _token_hash(token)})


def public(user):
    return {"id": user["id"], "email": user["email"], "created": user["created"]}


def check_password_rules(password):
    if not 8 <= len(password or "") <= 128:
        raise AuthError("Password must be 8 to 128 characters.")


def signup(email, password, accepted_terms):
    email = (email or "").strip().lower()
    if not EMAIL.match(email):
        raise AuthError("Please enter a valid email.")
    check_password_rules(password)
    if not accepted_terms:
        raise AuthError("Please accept the terms: you may only check apps you own or have written permission to test.")
    store = get_store()
    if store.find_one("users", {"email": email}):
        raise AuthError("An account with this email already exists. Log in instead.")
    now = datetime.now(timezone.utc).isoformat()
    user = {"id": uuid.uuid4().hex, "email": email, "password": hash_password(password),
            "created": now, "accepted_terms_at": now}
    store.insert("users", user)
    return public(user)


def login(email, password):
    email = (email or "").strip().lower()[:256]
    password = (password or "")[:128]
    count, first = _failures.get(email, (0, time.time()))
    if time.time() - first >= 300:           # the 5-minute window has passed: start counting again
        count, first = 0, time.time()
    if count >= 5:
        raise AuthError("Too many wrong passwords. Try again in 5 minutes.")
    user = get_store().find_one("users", {"email": email})
    ok = verify_password(password, user["password"] if user else _dummy_hash())   # same work either way
    if not user or not ok:
        _failures[email] = (count + 1, first)
        raise AuthError("Wrong email or password.")
    _failures.pop(email, None)
    return public(user)


def get_user(user_id):
    user = get_store().find_one("users", {"id": user_id}) if user_id else None
    return public(user) if user else None


def delete_account(user_id, password):
    """Delete the user, all their reports and all their sessions. Needs the password again."""
    store = get_store()
    user = store.find_one("users", {"id": user_id})
    if not user or not verify_password((password or "")[:128], user["password"]):
        raise AuthError("Wrong password.")
    store.delete("reports", {"user_id": user_id})
    store.delete("sessions", {"user_id": user_id})
    store.delete("users", {"id": user_id})
