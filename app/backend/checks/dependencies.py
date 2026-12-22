"""Rule check: installed packages with known security holes.

1. Read the exact versions from lockfiles (package-lock.json, requirements.txt with ==, poetry.lock,
   Pipfile.lock) or, failing that, the minimum version in package.json.
2. Ask the public OSV database (https://osv.dev, run by Google) which of them have known holes.
   We send only package names and versions, never code.
3. Check if the package is really imported by the app's code. Dev-only tools and unused packages
   get a lower severity.
"""
import json
import re
import time
import urllib.error
import urllib.request

from checks.common import CODE_SUFFIXES, finding, read, rel, ssl_context
from logs import log

AGENT = "dependencies"
CHECK = "dependencies"
OSV_BATCH = "https://api.osv.dev/v1/querybatch"
OSV_VULN = "https://api.osv.dev/v1/vulns/"
MAX_PACKAGES = 1000
MAX_DETAILS = 250


def parse_packages(root, files):
    """Returns {(ecosystem, name): {"version", "file", "dev"}}."""
    pkgs = {}
    by_name = {}
    for path in files:
        by_name.setdefault(path.name, []).append(path)
    for path in by_name.get("package-lock.json", []):
        try:
            data = json.loads(read(path))
        except ValueError:
            continue
        for key, info in (data.get("packages") or {}).items():
            if key and "node_modules/" in key and info.get("version"):
                name = key.rsplit("node_modules/", 1)[1]
                pkgs[("npm", name)] = {"version": info["version"], "file": rel(root, path), "dev": bool(info.get("dev"))}
        for name, info in (data.get("dependencies") or {}).items():   # lockfile v1
            if isinstance(info, dict) and info.get("version"):
                pkgs.setdefault(("npm", name), {"version": info["version"], "file": rel(root, path), "dev": bool(info.get("dev"))})
    lock_dirs = {str(p.parent) for p in by_name.get("package-lock.json", [])}
    for path in by_name.get("package.json", []):
        if str(path.parent) in lock_dirs:
            continue
        try:
            data = json.loads(read(path))
        except ValueError:
            continue
        for section, dev in (("dependencies", False), ("devDependencies", True)):
            for name, spec in (data.get(section) or {}).items():
                m = re.search(r"(\d+\.\d+\.\d+)", str(spec))
                if m:
                    pkgs.setdefault(("npm", name), {"version": m.group(1), "file": rel(root, path), "dev": dev,
                                                    "approx": True})
    for path in by_name.get("requirements.txt", []):
        for m in re.finditer(r"^\s*([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?\s*==\s*([\w.\-]+)", read(path), re.M):
            pkgs[("PyPI", m.group(1).lower())] = {"version": m.group(2), "file": rel(root, path), "dev": False}
    for path in by_name.get("poetry.lock", []):
        for m in re.finditer(r'\[\[package\]\]\s*name\s*=\s*"([^"]+)"\s*version\s*=\s*"([^"]+)"', read(path)):
            pkgs[("PyPI", m.group(1).lower())] = {"version": m.group(2), "file": rel(root, path), "dev": False}
    for path in by_name.get("Pipfile.lock", []):
        try:
            data = json.loads(read(path))
        except ValueError:
            continue
        for section, dev in (("default", False), ("develop", True)):
            for name, info in (data.get(section) or {}).items():
                if str(info.get("version", "")).startswith("=="):
                    pkgs[("PyPI", name.lower())] = {"version": info["version"][2:], "file": rel(root, path), "dev": dev}
    return dict(list(pkgs.items())[:MAX_PACKAGES])


def _post(url, body, timeout=30):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json",
                                                                               "User-Agent": "CheckAndShip"})
    with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as r:
        return json.loads(r.read())


def _get(url, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "CheckAndShip"}), timeout=timeout,
                                context=ssl_context()) as r:
        return json.loads(r.read())


def severity_of(vuln):
    level = str((vuln.get("database_specific") or {}).get("severity", "")).lower()
    if level in ("critical", "high", "medium", "low"):
        return level
    if level == "moderate":
        return "medium"
    for s in vuln.get("severity") or []:
        m = re.search(r"/AV:N/AC:L/PR:N", s.get("score", ""))
        if m:
            return "high"
    return "medium"


def fixed_version(vuln, name):
    for aff in vuln.get("affected") or []:
        if (aff.get("package") or {}).get("name", "").lower() != name.lower():
            continue
        for rng in aff.get("ranges") or []:
            for ev in rng.get("events") or []:
                if ev.get("fixed"):
                    return ev["fixed"]
    return ""


def fetch_details(ids):
    """Full OSV records for these ids, 8 at a time. Missing ones are simply left out."""
    from concurrent.futures import ThreadPoolExecutor

    def one(vid):
        try:
            return vid, _get(OSV_VULN + vid)
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            return vid, None
    started = time.time()
    with ThreadPoolExecutor(max_workers=8) as pool:
        out = {vid: data for vid, data in pool.map(one, ids) if data}
    log("http").info("GET %s<id> x%d -> %d ok %dms", OSV_VULN, len(ids), len(out), (time.time() - started) * 1000)
    return out


def version_key(v):
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.\-+]", v or "0")[:4])


def is_imported(name, code_texts):
    short = re.escape(name.split("/")[-1] if not name.startswith("@") else name)
    pattern = re.compile(rf"""(?:from\s+['"]{short}|require\(\s*['"]{short}|import\s+['"]{short}|^\s*(?:from|import)\s+{short.replace('-', '_')}\b)""", re.M | re.I)
    return any(pattern.search(t) for t in code_texts)


def scan(root, files):
    """Returns (metrics, findings). Network problems are reported in metrics, never fatal."""
    pkgs = parse_packages(root, files)
    metrics = {"packages": len(pkgs), "vulnerable": 0, "checked_with": "OSV.dev", "error": ""}
    if not pkgs:
        return metrics, []
    keys = list(pkgs)
    started = time.time()
    try:
        results = []
        for i in range(0, len(keys), 500):
            chunk = keys[i:i + 500]
            data = _post(OSV_BATCH, {"queries": [{"package": {"ecosystem": eco, "name": name},
                                                  "version": pkgs[(eco, name)]["version"]} for eco, name in chunk]})
            results += data.get("results", [])
        log("http").info("POST %s -> 200 %d packages %dms", OSV_BATCH, len(keys), (time.time() - started) * 1000)
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as error:
        log("http").warning("POST %s failed: %s", OSV_BATCH, getattr(error, "reason", error))
        metrics["error"] = "Could not reach the OSV vulnerability database; dependencies were not checked."
        return metrics, []
    code_texts = [read(p) for p in files if p.suffix.lower() in CODE_SUFFIXES][:3000]
    hits = [(key, res.get("vulns") or []) for key, res in zip(keys, results) if res.get("vulns")]
    wanted = list(dict.fromkeys(v["id"] for _, vulns in hits for v in vulns[:8]))[:MAX_DETAILS]
    details = fetch_details(wanted)
    found = []
    rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    for key, vulns in hits:
        metrics["vulnerable"] += 1
        eco, name = key
        info = pkgs[key]
        worst, fix, summary = None, "", ""
        ids = [v["id"] for v in vulns]
        for vid in ids[:8]:
            full = details.get(vid)
            if not full:
                continue
            sev = severity_of(full)
            if worst is None or rank[sev] < rank[worst]:
                worst = sev
            fix = max(fix, fixed_version(full, name), key=version_key) if fix else fixed_version(full, name)
            summary = summary or (full.get("summary") or "")[:160]
        worst = worst or "medium"                     # known issue, details unavailable: assume medium
        ids = ids[:6] + ([f"and {len(ids) - 6} more"] if len(ids) > 6 else [])
        used = is_imported(name, code_texts)
        if info.get("dev") or not used:
            worst = {"critical": "medium", "high": "low", "medium": "low", "low": "low"}[worst]
        note = "dev tool only" if info.get("dev") else ("not imported directly by the app" if not used else "used by the app")
        found.append(finding(f"dep:{eco}:{name}", CHECK, worst,
                             f"{name} {info['version']} has {len(vulns)} known security issue{'s' if len(vulns) > 1 else ''}"
                             f" ({note})",
                             (summary + ". " if summary else "") + f"Known issues: {', '.join(ids)}.",
                             f"Upgrade {name} to {fix} or newer." if fix else f"Upgrade {name} to the latest version.",
                             agent=AGENT, file=info["file"],
                             evidence=f"{name}@{info['version']}" + (" (version from package.json range)" if info.get("approx") else "")))
    return metrics, found
