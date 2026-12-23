"""The three tools an agent can use to look at code. Read-only, locked to the scan folder.

    list_files(folder, pattern)          what files exist
    read_file(path, start_line, end_line) the lines of one file, numbered
    search(pattern, path_glob)           grep-like search across files

Safety, on purpose:
- Paths are resolved and must stay inside the scan folder ("../" tricks are refused).
- Output is capped, so one call cannot flood the model's context.
- Secret-looking values are masked BEFORE the model sees them; .env values are always hidden.
- Nothing here writes files or runs the project's code.

These are LangChain tools, so every call shows up in the trace (callbacks fire automatically).
"""
import fnmatch
import re
import time
from pathlib import Path

from langchain_core.tools import StructuredTool

from checks.common import SKIP_DIRS, list_files as all_files, mask, mask_env_text, read

MAX_LIST = 300
MAX_LINES = 220
MAX_CHARS = 14000
MAX_HITS = 50


def make_tools(root):
    root = Path(root).resolve()
    files = [p.relative_to(root).as_posix() for p in all_files(root)]

    def safe_path(path):
        target = (root / (path or ".").strip().lstrip("/\\")).resolve()
        if not target.is_relative_to(root):
            raise ValueError("That path is outside the project.")
        return target

    def list_files(folder: str = ".", pattern: str = "") -> str:
        """List project files (dependency and build folders are left out).
        folder: subfolder to list, e.g. "src/api". pattern: optional glob on the file name, e.g. "*.sql"."""
        base = safe_path(folder).relative_to(root).as_posix()
        prefix = "" if base == "." else base.rstrip("/") + "/"
        hits = [f for f in files if f.startswith(prefix) and (not pattern or fnmatch.fnmatch(f.rsplit("/", 1)[-1], pattern))]
        more = f"\n... and {len(hits) - MAX_LIST} more (narrow the folder or pattern)" if len(hits) > MAX_LIST else ""
        return ("\n".join(hits[:MAX_LIST]) + more) if hits else "No files found."

    def read_file(path: str, start_line: int = 1, end_line: int = 0) -> str:
        """Read a file with line numbers. Reads up to 220 lines per call; use start_line/end_line for more."""
        target = safe_path(path)
        if not target.is_file():
            return f"File not found: {path}. Use list_files to see what exists."
        if SKIP_DIRS & set(target.relative_to(root).parts[:-1]):
            return "That folder holds dependencies or build output; it is not part of the review."
        text = read(target)
        text = mask_env_text(text) if target.name.startswith(".env") else mask(text)
        lines = text.splitlines()
        start = max(1, int(start_line or 1))
        end = min(len(lines), int(end_line) if end_line else start + MAX_LINES - 1, start + MAX_LINES - 1)
        out, size = [], 0
        for n in range(start, end + 1):
            row = f"{n:>5}| {lines[n - 1][:400]}"
            size += len(row)
            if size > MAX_CHARS:
                end = n - 1
                break
            out.append(row)
        tail = f"\n[lines {start}-{end} of {len(lines)}]"
        return ("\n".join(out) + tail) if out else f"[file has {len(lines)} lines]"

    def search(pattern: str, path_glob: str = "") -> str:
        """Search all project files for a regular expression (case-insensitive). Returns path:line: text.
        path_glob: optional filter like "src/**" or "*.ts"."""
        if len(pattern) > 200:
            return "Pattern too long."
        # A repeat inside a repeated group, like (a+)+ or (\w*)*, can take forever on a crafted line (ReDoS);
        # code we scan may try to steer the model into one. Those patterns are searched as plain text.
        nested = re.search(r"\([^)]*[+*}][^)]*\)\s*[+*{]", pattern)
        try:
            regex = re.compile(re.escape(pattern) if nested else pattern, re.I)
        except re.error:
            regex = re.compile(re.escape(pattern), re.I)
        hits = []
        deadline = time.monotonic() + 3.0   # a whole search never takes more than ~3 seconds
        for f in files:
            if time.monotonic() > deadline:
                return "\n".join(hits + ["... (search stopped after 3 seconds; narrow the pattern or path_glob)"])
            if path_glob and not (fnmatch.fnmatch(f, path_glob) or fnmatch.fnmatch(f.rsplit("/", 1)[-1], path_glob)):
                continue
            text = read(root / f)
            for n, line in enumerate(text.splitlines(), 1):
                if len(line) <= 600 and regex.search(line):
                    shown = mask_env_text(line) if f.rsplit("/", 1)[-1].startswith(".env") else mask(line)
                    hits.append(f"{f}:{n}: {shown.strip()[:200]}")
                    if len(hits) >= MAX_HITS:
                        return "\n".join(hits) + "\n... (more hits; narrow the search)"
        return "\n".join(hits) or "No matches."

    return [StructuredTool.from_function(fn) for fn in (list_files, read_file, search)]


def check_evidence(root, finding):
    """Does the quoted evidence really appear in that file near those lines?
    Returns (ok, corrected_line_start). Whitespace and masking differences are ignored."""
    root = Path(root).resolve()
    try:
        target = (root / finding.get("file", "")).resolve()
    except (OSError, ValueError):
        return False, 0
    if not target.is_relative_to(root) or not target.is_file():
        return False, 0
    quote_lines = [norm(l) for l in (finding.get("evidence") or "").splitlines() if norm(l)]
    if not quote_lines:
        return False, 0
    lines = [norm(l) for l in mask(read(target)).splitlines()]
    first = quote_lines[0]
    candidates = [i for i, l in enumerate(lines) if first and (first in l or l and l in first and len(l) > 8)]
    if not candidates:
        return False, 0
    wanted = int(finding.get("line_start") or 0)
    best = min(candidates, key=lambda i: abs(i + 1 - wanted))
    return True, best + 1


def norm(line):
    """Lower-case, no whitespace, no line-number prefix, masked values collapsed."""
    line = re.sub(r"^\s*\d+\|\s?", "", line)
    line = re.sub(r"…\[masked\]|\.\.\.", "", line)
    return re.sub(r"\s+", "", line).lower()[:160]
