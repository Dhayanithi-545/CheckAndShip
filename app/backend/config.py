"""All settings in one place. This is the ONLY file that reads environment variables.

Values come from real environment variables first (what a cloud host sets), then from
app/backend/.env (what you use on your own machine). `settings` is built once at import.

Dev vs cloud:
  APP_ENV=dev   http, cookies without the Secure flag, Langfuse tracing allowed.
  APP_ENV=prod  https only, Secure cookies, proxy headers trusted, SECRET_KEY required,
                Langfuse never attached (client code must not go to a third service).
Frontend and backend on different domains (cloud): set FRONTEND_URL to the frontend's
address; cookies then switch to SameSite=None automatically (see server.session_cookie).
"""
import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
APP_DIR = BACKEND_DIR.parent
DATA_DIR = APP_DIR / "data"
DIST_DIR = APP_DIR / "frontend" / "dist"


def load_env_file(path):
    """Read KEY=value lines into os.environ. Real environment variables always win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


def _get(name, default=""):
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Settings:
    app_env: str
    host: str
    port: int
    frontend_urls: tuple
    mongo_uri: str
    mongo_db: str
    secret_key: str
    groq_api_key: str
    groq_model: str
    log_level: str
    langfuse_public_key: str
    langfuse_secret_key: str
    langfuse_host: str
    google_client_id: str = ""
    google_client_secret: str = ""
    github_client_id: str = ""
    github_client_secret: str = ""
    oauth_redirect_base: str = ""

    @property
    def redirect_base(self):
        """The public address the browser uses for /api, where Google/GitHub send people back.
        Default: the first FRONTEND_URL (the Vite dev proxy forwards /api), else this server."""
        return (self.oauth_redirect_base or (self.frontend_urls[0] if self.frontend_urls else
                                             f"http://127.0.0.1:{self.port}")).rstrip("/")

    @property
    def is_prod(self):
        return self.app_env == "prod"

    @property
    def langfuse_on(self):
        """Langfuse only in dev, and only when both keys are set."""
        return not self.is_prod and bool(self.langfuse_public_key and self.langfuse_secret_key)

    def summary(self):
        """Safe one-line-per-setting summary for the start-up log. Never prints secret values."""
        return {
            "APP_ENV": self.app_env,
            "listen": f"{self.host}:{self.port}",
            "FRONTEND_URL": ", ".join(self.frontend_urls) or "(none: frontend served by this server only)",
            "database": f"MongoDB ({self.mongo_db})" if self.mongo_uri else "local JSON file (app/data/db.json)",
            "SECRET_KEY": "set" if self.secret_key else "not set (dev: random key in app/data/secret.key)",
            "free AI (Groq)": f"on ({self.groq_model})" if self.groq_api_key else "off (GROQ_API_KEY empty)",
            "LOG_LEVEL": self.log_level,
            "Langfuse tracing": "on" if self.langfuse_on else "off",
            "Google sign-in": "on" if self.google_client_id and self.google_client_secret else "off (GOOGLE_CLIENT_ID/SECRET empty)",
            "GitHub sign-in": "on" if self.github_client_id and self.github_client_secret else "off (GITHUB_CLIENT_ID/SECRET empty)",
            "OAuth callbacks": f"{self.redirect_base}/api/auth/oauth/<google|github>/callback",
        }


def load():
    load_env_file(BACKEND_DIR / ".env")
    app_env = _get("APP_ENV", "dev").lower()
    app_env = app_env if app_env in ("dev", "prod") else "dev"
    return Settings(
        app_env=app_env,
        host=_get("HOST") or ("0.0.0.0" if app_env == "prod" else "127.0.0.1"),
        port=int(_get("PORT", "8000") or 8000),
        frontend_urls=tuple(u.strip().rstrip("/") for u in _get("FRONTEND_URL").split(",") if u.strip()),
        mongo_uri=_get("MONGO_URI"),
        mongo_db=_get("MONGO_DB", "checkandship") or "checkandship",
        secret_key=_get("SECRET_KEY"),
        groq_api_key=_get("GROQ_API_KEY"),
        groq_model=_get("GROQ_MODEL", "openai/gpt-oss-120b") or "openai/gpt-oss-120b",
        log_level=(_get("LOG_LEVEL", "INFO") or "INFO").upper(),
        langfuse_public_key=_get("LANGFUSE_PUBLIC_KEY"),
        langfuse_secret_key=_get("LANGFUSE_SECRET_KEY"),
        langfuse_host=_get("LANGFUSE_HOST", "https://cloud.langfuse.com") or "https://cloud.langfuse.com",
        google_client_id=_get("GOOGLE_CLIENT_ID"),
        google_client_secret=_get("GOOGLE_CLIENT_SECRET"),
        github_client_id=_get("GITHUB_CLIENT_ID"),
        github_client_secret=_get("GITHUB_CLIENT_SECRET"),
        oauth_redirect_base=_get("OAUTH_REDIRECT_BASE"),
    )


def check_startup(s):
    """Problems that must stop the server, as plain sentences. Empty list = good to go."""
    problems = []
    if s.is_prod and not s.secret_key:
        problems.append("APP_ENV=prod needs SECRET_KEY (a long random string) in the environment.")
    if s.is_prod and not s.frontend_urls:
        problems.append("APP_ENV=prod needs FRONTEND_URL (the address of the frontend, e.g. https://app.example.com).")
    if s.mongo_uri:
        try:
            import pymongo  # noqa: F401
        except ImportError:
            problems.append("MONGO_URI is set but pymongo is not installed. Start the server with the project's "
                            "virtual environment: .venv\\Scripts\\python app\\backend\\main.py serve "
                            "(or: pip install -r app/backend/requirements.txt).")
    return problems


settings = load()
