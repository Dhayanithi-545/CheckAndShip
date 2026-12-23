"""Encrypt secrets we must keep on the server: users' saved AI keys and GitHub tokens.

AES-256-GCM (the `cryptography` package; we never write our own cipher). The key is derived
from SECRET_KEY with HKDF, so the database alone is useless to a thief: they also need
SECRET_KEY. Each value gets a fresh random 96-bit nonce. The "purpose" is bound in as
associated data, so a GitHub token can never be decrypted as an AI key or vice versa.

If SECRET_KEY changes, old values can no longer be read: open() returns None and the user
simply saves the key / connects GitHub again.
"""
import base64
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

VERSION = "v1"


def _key():
    import auth   # auth owns SECRET_KEY (env, or the dev file in app/data/secret.key)
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"checkandship-secretbox",
                info=b"secretbox v1").derive(auth.secret_key())


def seal(plaintext, purpose):
    """Encrypt a string. Returns 'v1.<base64 nonce+ciphertext>'."""
    nonce = os.urandom(12)
    sealed = AESGCM(_key()).encrypt(nonce, plaintext.encode(), purpose.encode())
    return f"{VERSION}.{base64.urlsafe_b64encode(nonce + sealed).decode()}"


def open_(token, purpose):
    """Decrypt what seal() made. Returns None if it was tampered with or SECRET_KEY changed."""
    try:
        version, data = (token or "").split(".", 1)
        raw = base64.urlsafe_b64decode(data)
        if version != VERSION or len(raw) < 29:
            return None
        return AESGCM(_key()).decrypt(raw[:12], raw[12:], purpose.encode()).decode()
    except (ValueError, InvalidTag, UnicodeDecodeError):
        return None


def hint(secret):
    """What the browser may see about a saved secret: its first few and last 4 characters."""
    secret = secret or ""
    return f"{secret[:6]}…{secret[-4:]}" if len(secret) > 14 else "…"
