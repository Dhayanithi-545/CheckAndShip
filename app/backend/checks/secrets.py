"""Rule check: secret keys and passwords inside the code (and inside the built website).

Fast and exact patterns run first. The Secrets agent then reads the lines around each hit to
decide real key vs placeholder, and hunts for secrets the patterns cannot see.
Values are always masked in findings; the raw value never leaves this function.
"""
import base64
import fnmatch
import json
import re
from pathlib import PurePosixPath

from checks.common import finding, line_of, line_text, mask, read, rel
from checks.intake import file_kind

AGENT = "secrets"
CHECK = "secret scan"
PATTERNS = [
    ("Supabase secret key", r"sb_secret_[A-Za-z0-9_\-]{10,}", "critical"),
    ("Stripe live secret key", r"\b[sr]k_live_[A-Za-z0-9]{10,}", "critical"),
    ("Stripe test secret key", r"\bsk_test_[A-Za-z0-9]{10,}", "medium"),
    ("Anthropic API key", r"\bsk-ant-[A-Za-z0-9_\-]{20,}", "critical"),
    ("OpenAI API key", r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_\-]{32,}", "critical"),
    ("OpenRouter API key", r"\bsk-or-v1-[A-Za-z0-9]{20,}", "critical"),
    ("Groq API key", r"\bgsk_[A-Za-z0-9]{20,}", "critical"),
    ("GitHub token", r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})", "critical"),
    ("AWS access key", r"\bAKIA[0-9A-Z]{16}\b", "critical"),
    ("Slack token", r"\bxox[baprs]-[A-Za-z0-9-]{10,}", "high"),
    ("SendGrid API key", r"\bSG\.[A-Za-z0-9_\-]{16,}\.[A-Za-z0-9_\-]{16,}", "high"),
    ("Google service account key", r"\"private_key_id\"\s*:\s*\"[a-f0-9]{20,}\"", "critical"),
    ("Private key", r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----", "critical"),
    ("Database password in a connection string",
     r"\b(?:mongodb(?:\+srv)?|postgres(?:ql)?|mysql|redis|amqp)://[^\s:/@'\"`]+:[^\s@'\"`]{3,}@[^\s'\"`]+", "critical"),
]
JWT = r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"
PLACEHOLDER = re.compile(r"x{4,}|your[_-]?|example|placeholder|changeme|dummy|<[^>]+>|\.\.\.|\*{3,}|replace[_-]?me|"
                         r"\$\{|process\.env|user:pass(word)?@|username:password@", re.I)
EXAMPLE_ENV = re.compile(r"\.(example|sample|template|dist|defaults?|tpl)$|example", re.I)
BROWSER_ENV_PREFIX = ("VITE_", "NEXT_PUBLIC_", "REACT_APP_", "EXPO_PUBLIC_", "PUBLIC_", "NUXT_PUBLIC_", "GATSBY_")
SKIP_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Pipfile.lock", "composer.lock"}


def jwt_role(token):
    """Read the 'role' inside a Supabase JWT key (no signature check needed)."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload)).get("role", "")
    except (ValueError, IndexError):
        return ""


def gitignore_patterns(root):
    path = root / ".gitignore"
    return [l.strip().lstrip("/") for l in read(path).splitlines() if l.strip() and not l.startswith("#")] if path.exists() else []


def is_ignored(relpath, patterns):
    name = PurePosixPath(relpath).name
    return any(fnmatch.fnmatch(name, p) or fnmatch.fnmatch(relpath, p) or fnmatch.fnmatch(relpath, f"**/{p}")
               for p in patterns if not p.startswith("!"))


def env_file_findings(root, path, where, source_kind, ignore):
    """A .env file inside the code: what does it expose?"""
    text = read(path)
    found = []
    if source_kind == "zip" and is_ignored(where, ignore):
        return found   # local settings file that git ignores: not in the repo, nothing exposed by the code
    keys = re.findall(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\S", text, re.M)
    if keys:
        found.append(finding(f"env-file:{where}", CHECK, "high",
                             f"A settings file with {len(keys)} values is committed to the code ({where})",
                             "Anyone who can see the repository can read every key and password in this file.",
                             "Remove the file from the repository, add `.env` to .gitignore, and replace (rotate) "
                             "every key that was in it.", agent=AGENT, file=where, line=1,
                             evidence="names: " + ", ".join(keys[:12])))
    return found


def browser_env_findings(path, where, text):
    """VITE_/NEXT_PUBLIC_ variables are copied into the website. A secret there is public."""
    found = []
    for m in re.finditer(r"^\s*((?:%s)[A-Z0-9_]*(?:SECRET|SERVICE_ROLE|PRIVATE|PASSWORD|TOKEN)[A-Z0-9_]*)\s*=\s*(\S+)"
                         % "|".join(BROWSER_ENV_PREFIX), text, re.M):
        if PLACEHOLDER.search(m.group(2)) or len(m.group(2)) < 8:
            continue
        line = line_of(text, m.start())
        found.append(finding(f"browser-env:{where}:{line}", CHECK, "critical",
                             f"A secret is put in a browser variable {m.group(1)} ({where}:{line})",
                             f"Variables starting with {m.group(1).split('_')[0]}_ are copied into the website, so every "
                             "visitor can read this value.",
                             "Rename it without the public prefix, use it only in server code, and rotate the key.",
                             agent=AGENT, file=where, line=line, evidence=mask(line_text(text, line))))
    return found


def scan(root, files, shipped, stack, source_kind="zip"):
    found, seen = [], set()
    ignore = gitignore_patterns(root)
    for path in list(files) + list(shipped):
        where = rel(root, path)
        if path.name in SKIP_FILES:
            continue
        shipped_file = path in shipped
        text = read(path)
        if path.name.startswith(".env"):
            if EXAMPLE_ENV.search(path.name):
                continue
            found += env_file_findings(root, path, where, source_kind, ignore)
            found += browser_env_findings(path, where, text)
        if path.suffix == ".map" and shipped_file:
            found.append(finding(f"source-map:{where}", CHECK, "medium",
                                 f"A source map is shipped with the website ({where})",
                                 "It lets any visitor read your original source code.",
                                 "Turn off production source maps in the build settings.", agent=AGENT, file=where))
            continue
        hits = [(name, sev, m) for name, pattern, sev in PATTERNS for m in re.finditer(pattern, text)]
        hits += [("Supabase service_role key", "critical", m) for m in re.finditer(JWT, text)
                 if jwt_role(m.group()) == "service_role"]
        for name, severity, match in hits:
            value = match.group()
            if PLACEHOLDER.search(value):
                continue
            line = line_of(text, match.start())
            fid = f"secret:{name}:{where}:{line}"
            if fid in seen:
                continue
            seen.add(fid)
            in_browser = shipped_file or file_kind(where, stack.get("parts", [])) == "browser"
            if severity == "critical" and not in_browser:
                severity = "high"
            place = "shipped to visitors' browsers" if in_browser else "committed to the code"
            found.append(finding(fid, CHECK, severity, f"{name} is {place} ({where}:{line})",
                                 "Anyone who finds this key can use your account with full power, skipping every "
                                 "security rule." if in_browser else
                                 "Anyone with access to the code (or a leaked copy) can use this key.",
                                 "Rotate the key now (make a new one, delete the old one). Keep it only in "
                                 "server-side environment variables.",
                                 f"{where}:{line}  value {value[:6]}…(hidden)",
                                 agent=AGENT, file=where, line=line, evidence=mask(line_text(text, line))))
    return found
