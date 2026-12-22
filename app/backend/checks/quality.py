"""Rule check: code quality numbers, like a small SonarQube. Measured, never run.

    duplication   blocks of 6+ meaningful lines that appear in more than one place
    complexity    per function: length in lines and decision points (if/for/while/case/&&/||/?/catch)
    tests         test files found
    coverage      read from an existing report (lcov.info, coverage-summary.json, coverage.xml)

We never run the project's tests: that would mean running untrusted code. So "coverage" is
only known when the project already has a coverage report in the repo.
"""
import ast
import hashlib
import json
import re
from collections import defaultdict

from checks.common import CODE_SUFFIXES, finding, read, rel

AGENT = "quality"
CHECK = "code quality"
WINDOW = 6
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|spec|e2e)/|\.(test|spec)\.[jt]sx?$|(^|/)test_[^/]+\.py$|_test\.(py|go)$")
TRIVIAL = re.compile(r"^(import |from \S+ import|export \{|export \*|#|//|/\*|\*|\}|\{|\)|\]|\);|\};|\]\);|else:|"
                     r"try:|pass$|return;?$|break;?$|<\/?div>|\"use client\"|'use client')")
DECISIONS = re.compile(r"\b(if|for|while|case|catch|elif|except)\b|&&|\|\||\?\?|(?<![?:])\?(?![.?:])")


def code_files(root, files):
    out = []
    for path in files:
        where = rel(root, path)
        if path.suffix.lower() in CODE_SUFFIXES and not where.endswith((".min.js", ".d.ts")) and "/migrations/" not in where:
            out.append((path, where))
    return out


def duplication(root, sources):
    """Find repeated blocks. Returns (duplicated_lines, total_lines, blocks)."""
    windows = defaultdict(list)          # hash -> [(file, first line)]
    meaningful = {}                      # file -> [(line_no, normalized text)]
    total = 0
    for path, where in sources:
        if TEST_PATH.search(where):
            continue
        rows = []
        for n, line in enumerate(read(path).splitlines(), 1):
            s = re.sub(r"\s+", " ", line.strip())
            if len(s) > 3 and not TRIVIAL.match(s):
                rows.append((n, s))
        total += len(rows)
        meaningful[where] = rows
        for i in range(len(rows) - WINDOW + 1):
            chunk = "\n".join(r[1] for r in rows[i:i + WINDOW])
            windows[hashlib.md5(chunk.encode()).hexdigest()].append((where, i))
    dup = defaultdict(set)               # file -> indexes of duplicated meaningful lines
    pairs = defaultdict(int)
    for places in windows.values():
        if len(places) < 2 or len(places) > 20:
            continue
        for where, i in places:
            dup[where].update(range(i, i + WINDOW))
        a, b = places[0], places[1]
        pairs[(a[0], meaningful[a[0]][a[1]][0], b[0], meaningful[b[0]][b[1]][0])] += 1
    dup_lines = sum(len(v) for v in dup.values())
    # merge neighbouring windows into blocks and keep the biggest
    blocks, seen = [], set()
    for (fa, la, fb, lb), size in sorted(pairs.items(), key=lambda kv: -kv[1]):
        key = (fa, la // 20, fb, lb // 20)
        if key in seen:
            continue
        seen.add(key)
        blocks.append({"file_a": fa, "line_a": la, "file_b": fb, "line_b": lb, "lines": size + WINDOW - 1})
    return dup_lines, total, blocks[:15]


def python_functions(text):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    out = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            score = 1
            for child in ast.walk(node):
                if isinstance(child, (ast.If, ast.For, ast.While, ast.AsyncFor, ast.ExceptHandler, ast.IfExp,
                                      ast.With, ast.Assert, ast.comprehension, ast.match_case)):
                    score += 1
                elif isinstance(child, ast.BoolOp):
                    score += len(child.values) - 1
            out.append({"name": node.name, "line": node.lineno, "length": (node.end_lineno or node.lineno) - node.lineno + 1,
                        "complexity": score})
    return out


JS_FUNC = re.compile(r"(?:function\s*\*?\s*([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{|"
                     r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>\s*\{|"
                     r"^\s*(?:async\s+)?([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{)", re.M)


def js_functions(text):
    out = []
    for m in JS_FUNC.finditer(text):
        name = m.group(1) or m.group(2) or m.group(3)
        if name in ("if", "for", "while", "switch", "catch", "return", "function"):
            continue
        start = m.end() - 1
        depth, i = 0, start
        while i < len(text):
            c = text[i]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            elif c in "'\"`":                         # skip strings so braces inside them do not count
                end = text.find(c, i + 1)
                while end != -1 and text[end - 1] == "\\":
                    end = text.find(c, end + 1)
                i = end if end != -1 else len(text)
            i += 1
        body = text[start:i]
        line = text.count("\n", 0, m.start()) + 1
        out.append({"name": name, "line": line, "length": body.count("\n") + 1,
                    "complexity": 1 + len(DECISIONS.findall(re.sub(r"//[^\n]*", "", body)))})
    return out


def coverage(root, files):
    """Line coverage from a report already in the repo, or None."""
    for path in files:
        name = path.name
        try:
            if name == "lcov.info":
                text = read(path)
                found = sum(int(x) for x in re.findall(r"^LF:(\d+)", text, re.M))
                hit = sum(int(x) for x in re.findall(r"^LH:(\d+)", text, re.M))
                if found:
                    return {"percent": round(100 * hit / found, 1), "file": rel(root, path)}
            elif name == "coverage-summary.json":
                pct = json.loads(read(path))["total"]["lines"]["pct"]
                return {"percent": float(pct), "file": rel(root, path)}
            elif name in ("coverage.xml", "cobertura.xml"):
                m = re.search(r'line-rate="([\d.]+)"', read(path))
                if m:
                    return {"percent": round(float(m.group(1)) * 100, 1), "file": rel(root, path)}
        except (ValueError, KeyError, TypeError):
            continue
    return None


def scan(root, files):
    """Returns (metrics, findings)."""
    sources = code_files(root, files)
    dup_lines, total, blocks = duplication(root, sources)
    functions = []
    for path, where in sources:
        if TEST_PATH.search(where):
            continue
        text = read(path)
        funcs = python_functions(text) if where.endswith(".py") else js_functions(text) \
            if path.suffix in (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte") else []
        functions += [{**f, "file": where} for f in funcs]
    tests = [w for _, w in sources if TEST_PATH.search(w)]
    cov = coverage(root, files)
    complex_fns = sorted([f for f in functions if f["complexity"] > 15 or f["length"] > 100],
                         key=lambda f: -(f["complexity"] * 2 + f["length"] / 10))
    pct = round(100 * dup_lines / total, 1) if total else 0.0
    metrics = {"code_files": len(sources) - len(tests), "code_lines": total, "duplicated_lines": dup_lines,
               "duplication_percent": pct, "duplicate_blocks": blocks[:10], "functions": len(functions),
               "complex_functions": complex_fns[:10], "test_files": len(tests), "coverage": cov,
               "avg_complexity": round(sum(f["complexity"] for f in functions) / len(functions), 1) if functions else 0}
    found = []
    if pct >= 5 and blocks:
        b = blocks[0]
        found.append(finding("dup:overall", CHECK, "medium" if pct >= 10 else "low",
                             f"{pct}% of the code is copy-pasted ({len(blocks)} repeated blocks)",
                             "When the same code lives in several places, a bug fixed in one place stays in the others. "
                             "This is how security checks get missed.",
                             "Move each repeated block into one shared function and call it from both places.",
                             agent=AGENT, file=b["file_a"], line=b["line_a"],
                             evidence=f"same {b['lines']} lines in {b['file_b']}:{b['line_b']}"))
    for f in complex_fns[:5]:
        found.append(finding(f"complex:{f['file']}:{f['line']}", CHECK, "low",
                             f"The function '{f['name']}' is hard to follow ({f['length']} lines, {f['complexity']} decision points)",
                             "Long functions with many branches are where bugs hide and tests miss cases.",
                             "Split it into smaller functions with one job each, and add tests for its branches.",
                             agent=AGENT, file=f["file"], line=f["line"]))
    if not tests and metrics["code_files"] >= 10:
        found.append(finding("tests:none", CHECK, "medium", "There are no automated tests",
                             "Every change can silently break login, payments or data rules, and nobody notices until users do.",
                             "Start with tests for login, the most important data rules and payments.", agent=AGENT))
    elif cov and cov["percent"] < 50:
        found.append(finding("tests:coverage", CHECK, "low", f"Tests cover only {cov['percent']}% of the code",
                             "Most of the code is not checked by tests.",
                             "Add tests for the riskiest paths first (auth, payments, data access).",
                             agent=AGENT, file=cov["file"]))
    return metrics, found
