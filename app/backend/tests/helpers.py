"""Shared test setup. Import this FIRST in every test file.

- Puts app/backend on the import path.
- Blanks settings that would reach real services (Mongo, Groq, Langfuse) BEFORE config loads.
- Sends all data to a temporary folder and a temporary JSON database.
- Stops the dependency check from calling the real OSV.dev (returns "no known issues").
"""
import io
import os
import sys
import tempfile
import zipfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
for name in ("MONGO_URI", "GROQ_API_KEY", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "SECRET_KEY"):
    os.environ[name] = ""
os.environ["APP_ENV"] = "dev"
os.environ["FRONTEND_URL"] = "http://localhost:5173"
os.environ["LOG_LEVEL"] = "WARNING"

import config  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="csh-test-"))
config.DATA_DIR = TMP

import db  # noqa: E402

db.set_store(db.JsonStore(TMP / "db.json"))

import checks.dependencies as dependencies  # noqa: E402

dependencies._post = lambda url, body, timeout=30: {"results": [{} for _ in body["queries"]]}

import server  # noqa: E402
from agents import graph  # noqa: E402

server.UPLOADS = TMP / "uploads"
graph.DATA_DIR = TMP

DEMO = BACKEND.parent / "demo-broken-app"
DEMO_HOLES = {  # every hole planted in the demo app must always be found (regression test)
    "secret:Supabase secret key:src/supabaseClient.js:8", "rls-off:notes", "policy:orders:orders readable",
    "policy:profiles:profiles readable", "policy:orders:orders insert", "definer:all_orders",
    "ai-open:supabase/functions/ai-chat/index.ts", "webhook:supabase/functions/stripe-webhook/index.ts",
    "bucket:invoices"}


def proof(email, password):
    """The password proof the browser sends (same as frontend/src/lib/passwordProof.js)."""
    import hashlib
    salt = ("checkandship-v1:" + email.strip().lower()).encode()
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000).hex()


def demo_zip():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for path in DEMO.rglob("*"):
            if path.is_file():
                z.write(path, "demo-broken-app/" + path.relative_to(DEMO).as_posix())
    return buffer.getvalue()
