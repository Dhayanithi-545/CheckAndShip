"""Step 1 of every scan: get the code onto disk safely and learn what kind of app it is.

- parse_github_url / download_github: public GitHub repos, any common link shape.
- unzip_safely: refuses path tricks and zip bombs, skips (does not crash on) entries Windows
  cannot create, encrypted entries, odd compression, junk folders like node_modules.
- describe_stack: languages, frameworks, app parts in a monorepo, platform and backend.

Every failure raises IntakeError with a message that is safe to show to the user
(never our server's folder paths).
"""
import json
import os
import re
import stat
import time
import urllib.error
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

from logs import log
from checks.common import CODE_SUFFIXES, SKIP_DIRS, read, rel, ssl_context

MAX_ZIP = 30 * 1024 * 1024           # 30 MB compressed (upload or GitHub download)
MAX_UNZIPPED = 300 * 1024 * 1024     # 300 MB of files we actually keep
MAX_ENTRIES = 20000                  # files we actually keep
MAX_PATH = 240                       # stay under Windows' 260-character limit
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".tiff", ".psd", ".mp4", ".mov", ".avi",
                   ".mp3", ".wav", ".ogg", ".zip", ".gz", ".tgz", ".rar", ".7z", ".pdf", ".woff", ".woff2", ".ttf",
                   ".otf", ".eot", ".exe", ".dll", ".so", ".dylib", ".jar", ".class", ".pyc", ".db", ".sqlite",
                   ".bin", ".onnx", ".pt", ".h5", ".pkl", ".parquet", ".avif", ".heic"}
WINDOWS_BAD = re.compile(r'[<>:"|?*\x00-\x1f]')
WINDOWS_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
GITHUB_URL = re.compile(
    r"^(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/([\w.-]{1,100}?)(?:\.git)?"
    r"(?:/(?:tree|blob)/([^?#]+?))?/?(?:[?#].*)?$")


class IntakeError(Exception):
    """A problem with the code the user gave us. The message is shown to the user as is."""


# ---------- GitHub ----------

def parse_github_url(url):
    """Return (owner, repo, ref_or_None, subfolder_or_None). Accepts /tree/<branch>/<path>, www., http, .git."""
    m = GITHUB_URL.match((url or "").strip())
    if not m:
        raise IntakeError("Use a GitHub link like https://github.com/owner/repo (public repos only).")
    owner, repo, rest = m.group(1), m.group(2), m.group(3)
    ref, sub = None, None
    if rest:
        parts = rest.strip("/").split("/")
        ref, sub = parts[0], "/".join(parts[1:]) or None
        if not re.fullmatch(r"[\w.-]{1,100}", ref) or ".." in ref or (sub and (".." in sub or not re.fullmatch(r"[\w./ -]{1,300}", sub))):
            raise IntakeError("That GitHub link has an unusual branch or folder name. Use the repo's main link.")
    return owner, repo, ref, sub


def download_github(url, zip_path):
    """Download a public repo as a zip (streamed to disk, size-capped). Returns (label, subfolder)."""
    owner, repo, ref, sub = parse_github_url(url)
    archive = f"https://codeload.github.com/{owner}/{repo}/zip/{ref or 'HEAD'}"
    label = f"github.com/{owner}/{repo}" + (f" ({ref})" if ref else "")
    started, size = time.time(), 0
    request = urllib.request.Request(archive, headers={"User-Agent": "CheckAndShip"})
    try:
        with urllib.request.urlopen(request, timeout=30, context=ssl_context()) as response, open(zip_path, "wb") as out:
            while chunk := response.read(1024 * 256):
                size += len(chunk)
                if size > MAX_ZIP:
                    raise IntakeError("The repo is bigger than 30 MB as a zip. Upload a zip without build "
                                      "folders, images and node_modules instead.")
                if time.time() - started > 180:
                    raise IntakeError("Downloading the repo took more than 3 minutes. Try again or upload a zip.")
                out.write(chunk)
            status = response.status
    except urllib.error.HTTPError as error:
        log("http").warning("GET %s -> %s", archive, error.code)
        error.close()
        if error.code == 404:
            raise IntakeError(f"Repo or branch not found: {label}. If the repo is private, upload a zip instead.") from None
        if error.code in (403, 429):
            raise IntakeError("GitHub is limiting downloads right now. Wait a few minutes or upload a zip.") from None
        raise IntakeError(f"GitHub answered with error {error.code}. Try again later or upload a zip.") from None
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as error:
        if isinstance(error, IntakeError):
            raise
        reason = getattr(error, "reason", error)
        log("http").warning("GET %s failed: %s", archive, reason)
        hint = " (an SSL certificate problem, often caused by a company proxy or antivirus)" if "CERTIFICATE" in str(reason).upper() else ""
        raise IntakeError(f"Could not reach GitHub{hint}. Check the internet connection or upload a zip.") from None
    log("http").info("GET %s -> %s %.1fMB %dms", archive, status, size / 1e6, (time.time() - started) * 1000)
    return label, sub


# ---------- zip ----------

def _skip_reason(info):
    """Why an entry is not extracted, or None to extract it."""
    name = info.filename.replace("\\", "/")
    parts = [p for p in PurePosixPath(name).parts if p not in ("", "/")]
    if info.is_dir() or not parts:
        return "folder"
    # Build output (dist, build, out) is kept: it is what visitors download, so we look for shipped secrets in it.
    if (SKIP_DIRS - {"dist", "build", "out", ".output"}) & set(parts[:-1]):
        return "skipped folder"
    if Path(parts[-1]).suffix.lower() in BINARY_SUFFIXES:
        return "binary"
    if info.flag_bits & 0x1:
        return "encrypted"
    if stat.S_ISLNK(info.external_attr >> 16):
        return "symlink"
    for p in parts:
        if WINDOWS_BAD.search(p) or p.rstrip(" .") != p or p.split(".")[0].lower() in WINDOWS_RESERVED:
            return "name not allowed on Windows"
    return None


def unzip_safely(zip_path, dest):
    """Unpack a zip. Returns (root_folder, stats). Never trusts sizes or names the zip claims."""
    dest = Path(dest).resolve()
    stats = Counter()
    written = 0
    try:
        z = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError):
        raise IntakeError("That file is not a valid zip.") from None
    with z:
        for info in z.infolist():
            reason = _skip_reason(info)
            if reason == "folder":
                continue
            target = (dest / info.filename.replace("\\", "/")).resolve()
            if not target.is_relative_to(dest):
                raise IntakeError("The zip contains unsafe paths (files that try to escape the folder).")
            if reason:
                stats[reason] += 1
                continue
            if len(str(target)) > MAX_PATH:
                stats["path too long"] += 1
                continue
            if stats["extracted"] >= MAX_ENTRIES:
                raise IntakeError("The zip has more than 20,000 source files. Upload only the app's own code.")
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, open(target, "wb") as out:
                    while chunk := src.read(1024 * 1024):   # count real bytes: never trust the sizes in the zip
                        written += len(chunk)
                        if written > MAX_UNZIPPED:
                            raise IntakeError("The zip is bigger than 300 MB unpacked, even without node_modules "
                                              "and build folders. Upload only the app's own code.")
                        out.write(chunk)
                stats["extracted"] += 1
            except IntakeError:
                raise
            except (NotImplementedError, RuntimeError, zipfile.BadZipFile, OSError, EOFError) as error:
                stats["unreadable"] += 1
                log("scan").debug("skipped zip entry (%s): %s", type(error).__name__, info.filename[-80:])
                target.unlink(missing_ok=True)
    if not stats["extracted"]:
        raise IntakeError("The zip has no source files we can read.")
    entries = list(dest.iterdir())
    root = entries[0] if len(entries) == 1 and entries[0].is_dir() else dest   # GitHub zips have one top folder
    return root, dict(stats)


# ---------- what kind of app is this? ----------

FRAMEWORKS = {  # package name -> (label, kind)   kind: web = runs in the browser, server = runs on a server
    "next": ("Next.js", "web+server"), "react": ("React", "web"), "vue": ("Vue", "web"), "nuxt": ("Nuxt", "web+server"),
    "svelte": ("Svelte", "web"), "@sveltejs/kit": ("SvelteKit", "web+server"), "@angular/core": ("Angular", "web"),
    "vite": ("Vite", "web"), "astro": ("Astro", "web"), "react-native": ("React Native", "web"), "expo": ("Expo", "web"),
    "express": ("Express", "server"), "fastify": ("Fastify", "server"), "@nestjs/core": ("NestJS", "server"),
    "koa": ("Koa", "server"), "hono": ("Hono", "server"), "socket.io": ("Socket.IO", "server"),
    "mongoose": ("Mongoose", "server"), "prisma": ("Prisma", "server"), "@prisma/client": ("Prisma", "server"),
    "drizzle-orm": ("Drizzle", "server"), "@supabase/supabase-js": ("Supabase client", ""),
    "firebase": ("Firebase", ""), "firebase-admin": ("Firebase Admin", "server"), "stripe": ("Stripe", "server"),
    "openai": ("OpenAI SDK", ""), "@anthropic-ai/sdk": ("Anthropic SDK", ""), "@google/generative-ai": ("Gemini SDK", ""),
    "groq-sdk": ("Groq SDK", ""), "langchain": ("LangChain", ""), "jsonwebtoken": ("JWT", "server"),
    "passport": ("Passport", "server"), "next-auth": ("NextAuth", ""), "@clerk/nextjs": ("Clerk", ""),
}
PY_FRAMEWORKS = {"fastapi": "FastAPI", "flask": "Flask", "django": "Django", "streamlit": "Streamlit",
                 "langchain": "LangChain", "openai": "OpenAI SDK", "anthropic": "Anthropic SDK", "pymongo": "PyMongo",
                 "sqlalchemy": "SQLAlchemy", "supabase": "Supabase client", "groq": "Groq SDK", "celery": "Celery",
                 "google-generativeai": "Gemini SDK", "google-genai": "Gemini SDK", "uvicorn": "Uvicorn"}
LANGUAGES = {".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript", ".ts": "TypeScript",
             ".tsx": "TypeScript", ".py": "Python", ".vue": "Vue", ".svelte": "Svelte", ".go": "Go", ".rb": "Ruby",
             ".php": "PHP", ".java": "Java", ".kt": "Kotlin", ".cs": "C#", ".rs": "Rust", ".swift": "Swift",
             ".dart": "Dart", ".sql": "SQL"}


def _package_deps(path):
    try:
        data = json.loads(read(path) or "{}")
    except ValueError:
        return {}, {}
    return data.get("dependencies") or {}, data.get("devDependencies") or {}


def describe_stack(root, files):
    """Facts about the app, found by rules. The Scout agent builds on this."""
    root = Path(root)
    rels = [rel(root, p) for p in files]
    langs = Counter(LANGUAGES[p.suffix.lower()] for p in files if p.suffix.lower() in LANGUAGES)
    frameworks, parts = set(), []
    for path in files:
        r = rel(root, path)
        folder = str(PurePosixPath(r).parent)
        if path.name == "package.json":
            deps, dev = _package_deps(path)
            found = {FRAMEWORKS[d] for d in {**deps, **dev} if d in FRAMEWORKS}
            frameworks |= {label for label, _ in found}
            kinds = {k for _, kind in found for k in kind.split("+") if k}
            parts.append({"path": folder, "manifest": "package.json",
                          "kind": "+".join(sorted(kinds)) or ("server" if not deps else "unknown")})
        elif path.name in ("requirements.txt", "pyproject.toml", "Pipfile"):
            text = read(path).lower()
            found = {label for name, label in PY_FRAMEWORKS.items() if re.search(rf"(^|[\s\"']){re.escape(name)}\b", text, re.M)}
            frameworks |= found
            parts.append({"path": folder, "manifest": path.name, "kind": "server"})
    platform_markers = [("Lovable", any("lovable-tagger" in read(p) for p in files if p.name == "package.json")
                         or (root / ".lovable").exists()),
                        ("Bolt", (root / ".bolt").exists()), ("Replit", (root / ".replit").exists()),
                        ("Cursor", (root / ".cursor").exists() or (root / ".cursorrules").exists()),
                        ("v0", any(r.endswith("components.json") for r in rels) and "Next.js" in frameworks)]
    platform = next((name for name, hit in platform_markers if hit), "unknown")
    backends = []
    if any(r.startswith("supabase/") or "/supabase/" in r for r in rels) or "Supabase client" in frameworks:
        backends.append("Supabase")
    if any(PurePosixPath(r).name in ("firestore.rules", "database.rules.json", "firebase.json") for r in rels) \
            or "Firebase" in frameworks or "Firebase Admin" in frameworks:
        backends.append("Firebase")
    if "Mongoose" in frameworks or "PyMongo" in frameworks:
        backends.append("MongoDB")
    if "Prisma" in frameworks or any(r.endswith("schema.prisma") for r in rels):
        backends.append("Prisma (SQL)")
    if "SQLAlchemy" in frameworks or "Django" in frameworks:
        backends.append("SQL database")
    tests = [r for r in rels if re.search(r"(^|/)(tests?|__tests__|spec)/|\.(test|spec)\.[jt]sx?$|(^|/)test_[^/]+\.py$|_test\.py$", r)]
    return {
        "platform": platform,
        "backend": " + ".join(dict.fromkeys(backends)) or "unknown",
        "languages": [name for name, _ in langs.most_common(6)],
        "frameworks": sorted(frameworks),
        "parts": sorted(parts, key=lambda p: p["path"])[:20],
        "files_scanned": len(files),
        "code_files": sum(p.suffix.lower() in CODE_SUFFIXES for p in files),
        "test_files": len(tests),
    }


def file_kind(relpath, parts):
    """'server' or 'browser' for one file, using the nearest app part and folder names."""
    pieces = relpath.lower().split("/")
    server_dirs = {"functions", "api", "server", "backend", "netlify", "scripts", "routes", "controllers", "middleware",
                   "middlewares", "services", "models", "workers", "jobs", "lambda", "edge-functions", "supabase"}
    if server_dirs & set(pieces[:-1]) or relpath.endswith(".py"):
        return "server"
    if re.search(r"(^|/)(server|middleware|route)\.(js|ts|mjs)$", relpath):
        return "server"
    best = None
    for part in parts:
        prefix = "" if part["path"] in (".", "") else part["path"].rstrip("/") + "/"
        if relpath.startswith(prefix) and (best is None or len(prefix) > len(best[0])):
            best = (prefix, part["kind"])
    kind = best[1] if best else "unknown"
    if kind == "server":
        return "server"
    if "web" in kind:
        return "browser"
    return "server" if os.path.basename(relpath).startswith(("server", "app.py", "index.py")) else "browser" \
        if pieces[0] in ("src", "app", "pages", "components", "public", "frontend", "client", "web") else "unknown"
