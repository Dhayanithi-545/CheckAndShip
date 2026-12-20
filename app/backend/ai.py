"""Optional AI help: rewrite each finding in friendlier plain English.

Rules (from safe-security-testing):
- The AI never decides what is a finding. Our checks do. The AI only rewords.
- We send only finding titles and explanations, never client code, and we redact secrets first.
- consent "none"        -> no AI at all (default)
  consent "no-training" -> only providers that say they do not train on inputs (Groq)
  consent "any"         -> Groq first, then Gemini free tier (may train on inputs; client must agree in writing)
- Answers are cached on disk and each run has a hard call budget.
"""
import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

CACHE_FILE = Path(__file__).resolve().parent.parent / "reports" / ".ai_cache.json"
MAX_CALLS_PER_RUN = 3

SECRET_LIKE = r"(sb_secret_|sk_live_|sk_test_|sk-|gsk_|gh[pousr]_|AKIA|eyJ)[A-Za-z0-9_.\-]+|[\w.+-]+@[\w-]+\.[\w.]+"


def redact(text):
    return re.sub(SECRET_LIKE, "[hidden]", text)


def post_json(url, body, headers):
    request = urllib.request.Request(url, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", **headers}, method="POST")
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read())


def ask_groq(prompt):
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        return None
    data = post_json("https://api.groq.com/openai/v1/chat/completions",
                     {"model": os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"),
                      "messages": [{"role": "user", "content": prompt}]},
                     {"Authorization": f"Bearer {key}"})
    return data["choices"][0]["message"]["content"]


def ask_gemini(prompt):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    model = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
    data = post_json(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                     {"contents": [{"role": "user", "parts": [{"text": prompt}]}]},
                     {"x-goog-api-key": key})
    return data["candidates"][0]["content"]["parts"][0]["text"]


class Router:
    """Try providers in order; skip one that fails. Stop when the call budget is used."""

    def __init__(self, consent):
        self.providers = {"none": [], "no-training": [ask_groq], "any": [ask_groq, ask_gemini]}.get(consent, [])
        self.calls_left = MAX_CALLS_PER_RUN
        self.cache = json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}

    def ask(self, prompt):
        key = hashlib.sha256(prompt.encode()).hexdigest()
        if key in self.cache:
            return self.cache[key]
        for provider in self.providers:
            if self.calls_left <= 0:
                return None
            self.calls_left -= 1
            try:
                answer = provider(prompt)
            except (urllib.error.URLError, KeyError, IndexError, ValueError, TimeoutError):
                continue
            if answer:
                self.cache[key] = answer
                CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
                CACHE_FILE.write_text(json.dumps(self.cache, indent=1), encoding="utf-8")
                return answer
        return None


def explain(findings, consent="none"):
    """Add a 'plain' field to each finding if the AI is allowed and answers. Otherwise change nothing."""
    router = Router(consent)
    if not router.providers or not findings:
        return findings
    items = [{"id": f["id"], "title": redact(f["title"]), "why": redact(f["why"])} for f in findings]
    prompt = ("You explain app security findings to a non-technical founder. For each item, write ONE calm, "
              "plain-English sentence (max 30 words) on what could happen to their users or bill. No jargon, "
              "no fear words like 'breach'. Do not add new problems. Reply with ONLY a JSON array of "
              '{"id": ..., "plain": ...}.\n\n' + json.dumps(items))
    answer = router.ask(prompt)
    match = re.search(r"\[.*\]", answer or "", re.S)
    try:
        plain = {x["id"]: x["plain"] for x in json.loads(match.group())} if match else {}
    except (ValueError, KeyError, TypeError):
        plain = {}
    for f in findings:
        if plain.get(f["id"]):
            f["plain"] = plain[f["id"]]
    return findings
