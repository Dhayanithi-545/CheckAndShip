"""Shared pieces for all rule-based checks: the finding shape, file listing, reading, masking.

A *finding* is one problem. Rule checks and AI agents produce the same shape, so the
verifier and the report treat them alike:

    id          stable id (re-test matches on it), includes the line so ids never repeat
    agent       which team member found it: secrets, access_control, app_security, dependencies, quality
    check       human label shown in reports ("secret scan", "rule review", ...)
    severity    critical | high | medium | low
    confidence  high | medium | low   (rules = high; AI = what the verifier decided)
    title, why, fix
    file, line_start, line_end, evidence   where it is and the exact lines (masked)
    where       short "file:line" text for reports
    source      rule | ai
    status      open | fixed
"""
import os
import re
from pathlib import Path

SEVERITIES = ["critical", "high", "medium", "low"]

# Folders we never read: installed packages, build output, caches, version control.
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "env", "__pycache__", ".next", ".nuxt", ".turbo", ".cache",
             "dist", "build", "out", ".output", ".vercel", ".netlify", "coverage", ".nyc_output", "vendor",
             "bower_components", ".svelte-kit", ".parcel-cache", ".pytest_cache", ".mypy_cache", ".idea", ".vscode",
             "target", "bin", "obj", ".gradle", "Pods", ".expo", ".angular", "storybook-static"}
# Build folders are skipped for reading code, but we still look inside them for shipped secrets & source maps.
SHIPPED_DIRS = {"dist", "build", "out", ".output", "public"}
CODE_SUFFIXES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".vue", ".svelte", ".go", ".rb", ".php",
                 ".java", ".kt", ".cs", ".rs", ".swift", ".dart", ".astro"}
TEXT_SUFFIXES = CODE_SUFFIXES | {".json", ".sql", ".html", ".rules", ".toml", ".yaml", ".yml", ".txt", ".map",
                                 ".env", ".prisma", ".graphql", ".gql", ".ini", ".cfg", ".xml", ".sh", ".ps1",
                                 ".lock", ".info", ".properties", ".gradle", ".tf"}
TEXT_NAMES = {"Dockerfile", "Procfile", "Gemfile", "Pipfile", "Makefile", ".npmrc", ".gitignore", "requirements.txt"}
MAX_FILE_BYTES = 2_000_000


def finding(fid, check, severity, title, why, fix, where="", *, agent="", file="", line=0, line_end=0,
            evidence="", source="rule", confidence="high"):
    """One problem we found. `fid` is a stable id so the re-test can match it."""
    return {"id": fid, "agent": agent, "check": check, "severity": severity, "confidence": confidence,
            "title": title, "why": why, "fix": fix, "where": where or (f"{file}:{line}" if line else file),
            "file": file, "line_start": line, "line_end": line_end or line, "evidence": evidence,
            "proof": "", "source": source, "status": "open"}


def is_text_file(path):
    return path.suffix.lower() in TEXT_SUFFIXES or path.name in TEXT_NAMES or path.name.startswith(".env")


def list_files(root):
    """All readable text files under root (relative Paths are resolved by the caller), skipping caches."""
    files = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(names):
            path = Path(folder) / name
            try:
                if is_text_file(path) and path.stat().st_size <= MAX_FILE_BYTES:
                    files.append(path)
            except OSError:
                continue
    return files


def list_shipped_files(root):
    """JavaScript, source maps and env files inside build output folders (what a visitor's browser downloads)."""
    found = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS or d in SHIPPED_DIRS]
        dirs[:] = [d for d in dirs if d not in {"node_modules", ".git"}]
        rel_parts = set(Path(folder).relative_to(root).parts)
        if not rel_parts & SHIPPED_DIRS:
            continue
        for name in names:
            path = Path(folder) / name
            if path.suffix in (".js", ".map", ".mjs") or name.startswith(".env"):
                try:
                    if path.stat().st_size <= MAX_FILE_BYTES:
                        found.append(path)
                except OSError:
                    continue
    return found


def read(path):
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def rel(root, path):
    return Path(path).relative_to(root).as_posix()


def line_of(text, index):
    return text.count("\n", 0, index) + 1


def line_text(text, line_no):
    lines = text.splitlines()
    return lines[line_no - 1].strip()[:300] if 0 < line_no <= len(lines) else ""


SECRET_VALUE = re.compile(
    r"(?<![A-Za-z0-9_])(sb_secret_|sk_live_|sk_test_|rk_live_|whsec_|sk-ant-|sk-or-|sk-proj-|sk-|gsk_|gh[pousr]_|"
    r"github_pat_|AKIA|AIza|xox[baprs]-|SG\.|eyJ)[A-Za-z0-9_.\-]{6,}"
    r"|(?<=://)[^/\s:@'\"]+:[^/\s@'\"]+(?=@)")
# Whole private-key blocks, including the "\n"-escaped form inside service-account JSON files.
PEM_BLOCK = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.S)
# A literal value given to a secret-sounding name: password = "...", "api_key": '...', SECRET: abc123...
SECRET_NAME = r"[\w.-]*(?:secret|passw(?:or)?d|pwd|token|private[_-]?key|api[_-]?key|access[_-]?key|auth[_-]?key)[\w.-]*"
NAMED_SECRET = re.compile(
    rf"(?i)(\b{SECRET_NAME}[\"']?\s*[:=]\s*)(?:([\"'`])([^\"'`\s$]{{6,}})\2|([A-Za-z0-9_+/=-]{{8,}})(?=\s*$))", re.M)


def mask(text):
    """Hide secret-looking values (keep 4 characters). Used before anything reaches an AI model or a report."""
    text = PEM_BLOCK.sub("-----BEGIN PRIVATE KEY-----[masked]-----END PRIVATE KEY-----", text)
    text = NAMED_SECRET.sub(lambda m: f"{m.group(1)}{m.group(2) or ''}[masked]{m.group(2) or ''}", text)
    return SECRET_VALUE.sub(lambda m: m.group(0)[:4] + "…[masked]", text)


def mask_env_text(text):
    """For .env-style files: keep the variable names, hide every value."""
    def hide(m):
        value = m.group(2)
        return f"{m.group(1)}={value[:4] + '…[masked]' if len(value) > 4 else value}"
    return re.sub(r"^(\s*[A-Za-z_][A-Za-z0-9_.]*)\s*=\s*(.*)$", hide, text, flags=re.M)


def ssl_context():
    """Normal certificate checking, minus Python 3.13+'s extra-strict X.509 rule. Company networks that
    inspect HTTPS often use a CA certificate that fails only that rule ("Basic Constraints of CA cert
    not marked critical"). Certificates are still verified against the system's trusted CAs."""
    import ssl
    ctx = ssl.create_default_context()
    ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
    return ctx


def sort_findings(findings):
    findings.sort(key=lambda f: (SEVERITIES.index(f["severity"]), f.get("file", ""), f.get("line_start", 0)))
    return findings
