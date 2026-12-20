"""Bring-your-own-key AI: each user gives their own API key; we find out whose key it is.

Supported: Anthropic (Claude), OpenAI, Google Gemini, Groq, OpenRouter.
- detect_provider(key) guesses the provider from the key's prefix. If it cannot, the user picks.
- list_models(provider, key) checks the key works AND returns the models it can use.
- explain(findings, ai) rewrites each finding in plain English with the user's model.

Rules (from safe-security-testing):
- The AI never decides what is a finding. Our checks do. The AI only rewords.
- We send only finding titles and explanations, never code, with secrets and emails removed.
- Keys are used for one request and never saved on the server.
"""
import hashlib
import json
import os
import re
import urllib.error
import urllib.request

PROVIDERS = {
    "anthropic": {"name": "Anthropic (Claude)", "prefix": "sk-ant-", "suggested": "claude-opus-5-5",
                  "may_train": False},
    "openrouter": {"name": "OpenRouter", "prefix": "sk-or-", "suggested": None, "may_train": True,
                   "base": "https://openrouter.ai/api/v1"},
    "groq": {"name": "Groq", "prefix": "gsk_", "suggested": "openai/gpt-oss-120b", "may_train": False,
             "base": "https://api.groq.com/openai/v1"},
    "gemini": {"name": "Google Gemini", "prefix": "AIza", "suggested": "gemini-3.8-flash", "may_train": True},
    "openai": {"name": "OpenAI", "prefix": "sk-", "suggested": None, "may_train": False,
               "base": "https://api.openai.com/v1"},
}
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
# Claude models that accept the server-side refusal fallback (see the claude-api skill).
CLAUDE_FALLBACK_MODELS = ("claude-fable-5", "claude-opus-5", "claude-sonnet-5-5")
SECRET_LIKE = r"(sb_secret_|sk_live_|sk_test_|sk-|gsk_|gh[pousr]_|AKIA|AIza|eyJ)[A-Za-z0-9_.\-]+|[\w.+-]+@[\w-]+\.[\w.]+"
_cache = {}


class AIError(Exception):
    pass


MODEL_ID = re.compile(r"^[A-Za-z0-9][\w.:/@-]{0,119}$")   # stops "../" tricks in provider URLs


def server_ai():
    """The free fallback: Check&Ship's own Groq key from .env (GROQ_API_KEY). None if not set."""
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        return None
    return {"provider": "groq", "key": key, "model": os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"),
            "shared": True}


def server_ai_status():
    """What the UI may show about the free AI. Never includes the key."""
    s = server_ai()
    return {"available": bool(s), "provider": "Groq" if s else None, "model": s["model"] if s else None}


def detect_provider(key):
    """Order matters: 'sk-ant-' and 'sk-or-' must be tested before plain 'sk-' (OpenAI)."""
    key = (key or "").strip()
    return next((pid for pid, p in PROVIDERS.items() if key.startswith(p["prefix"])), None)


def redact(text):
    return re.sub(SECRET_LIKE, "[hidden]", text)


# ---------- HTTP helpers (for the non-Anthropic providers) ----------

def http(method, url, headers, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method,
                                     headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        reason = {401: "the key was rejected", 403: "the key has no access", 404: "model or endpoint not found",
                  429: "rate limit or free quota reached"}.get(error.code, f"provider error {error.code}")
        raise AIError(f"{reason.capitalize()}.") from None
    except (urllib.error.URLError, TimeoutError):
        raise AIError("Could not reach the AI provider.") from None


def bearer(key):
    return {"Authorization": f"Bearer {key}"}


# ---------- Anthropic (official SDK, loaded only when needed) ----------

def anthropic_client(key):
    try:
        import anthropic
    except ImportError:
        raise AIError("Anthropic support needs the SDK: pip install anthropic") from None
    return anthropic, anthropic.Anthropic(api_key=key)


def anthropic_call(fn):
    """Run one SDK call and turn the SDK's typed errors into a short message for the user."""
    import anthropic
    try:
        return fn()
    except anthropic.AuthenticationError:
        raise AIError("The key was rejected.") from None
    except anthropic.PermissionDeniedError:
        raise AIError("The key has no access to this model.") from None
    except anthropic.NotFoundError:
        raise AIError("Model not found.") from None
    except anthropic.RateLimitError:
        raise AIError("Rate limit reached. Try again later.") from None
    except anthropic.APIStatusError as error:
        raise AIError(f"Anthropic error {error.status_code}.") from None
    except anthropic.APIConnectionError:
        raise AIError("Could not reach Anthropic.") from None


def anthropic_models(key):
    _, client = anthropic_client(key)
    return anthropic_call(lambda: [m.id for m in client.models.list()])


def anthropic_chat(key, model, prompt):
    _, client = anthropic_client(key)
    messages = [{"role": "user", "content": prompt}]
    if model.startswith(CLAUDE_FALLBACK_MODELS):
        # Current models: low effort is enough for rewording; fall back on a refusal instead of failing.
        response = anthropic_call(lambda: client.beta.messages.create(
            model=model, max_tokens=16000, messages=messages, output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default"))
    else:
        response = anthropic_call(lambda: client.messages.create(model=model, max_tokens=16000, messages=messages))
    if response.stop_reason == "refusal":
        raise AIError("The model declined this request.")
    return "".join(block.text for block in response.content if block.type == "text")


# ---------- the two public operations ----------

def list_models(provider, key):
    """Check the key and return the model ids it can use (suggested/free ones first)."""
    if provider not in PROVIDERS:
        raise AIError("Unknown provider.")
    if provider == "anthropic":
        models = anthropic_models(key)
    elif provider == "gemini":
        data = http("GET", f"{GEMINI_BASE}/models?pageSize=200", {"x-goog-api-key": key})
        models = [m["name"].removeprefix("models/") for m in data.get("models", [])
                  if "generateContent" in m.get("supportedGenerationMethods", [])]
    else:
        data = http("GET", PROVIDERS[provider]["base"] + "/models", bearer(key))
        models = [m["id"] for m in data.get("data", [])]
        if provider == "openrouter":
            models.sort(key=lambda m: not m.endswith(":free"))   # free models first
        if provider == "openai":
            models = [m for m in models if m.startswith(("gpt", "o"))] or models
    suggested = PROVIDERS[provider]["suggested"]
    if suggested in models:
        models.remove(suggested)
        models.insert(0, suggested)
    return models


def chat(provider, key, model, prompt):
    if provider == "anthropic":
        return anthropic_chat(key, model, prompt)
    if provider == "gemini":
        data = http("POST", f"{GEMINI_BASE}/models/{model}:generateContent", {"x-goog-api-key": key},
                    {"contents": [{"role": "user", "parts": [{"text": prompt}]}]})
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError):
            raise AIError("Gemini returned no text.") from None
    if provider in PROVIDERS:
        data = http("POST", PROVIDERS[provider]["base"] + "/chat/completions", bearer(key),
                    {"model": model, "messages": [{"role": "user", "content": prompt}]})
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError):
            raise AIError("The provider returned no text.") from None
    raise AIError("Unknown provider.")


def explain(findings, ai=None):
    """Add a 'plain' sentence to each finding.

    Uses the user's own key ({"provider", "key", "model"}) if given; otherwise Check&Ship's free
    Groq key from .env; otherwise nothing. Always returns a note saying what happened and why.
    Any AI problem is reported, never fatal: the checks still stand without it.
    """
    if not findings:
        return ""
    if not ai or not ai.get("key"):
        ai = server_ai()
        if not ai:
            return ("AI explanations are off: you have not added an AI key in AI settings, and this server has no "
                    "free AI key set up (GROQ_API_KEY is missing in .env).")
    provider, model = ai.get("provider") or detect_provider(ai["key"]), ai.get("model")
    if provider not in PROVIDERS or not model:
        return "AI explanations skipped: choose a provider and model in AI settings."
    if not MODEL_ID.match(model) or ".." in model:
        return "AI explanations skipped: that model name is not valid."
    who = "Check&Ship's free AI (Groq)" if ai.get("shared") else PROVIDERS[provider]["name"]
    items = [{"id": f["id"], "title": redact(f["title"]), "why": redact(f["why"])} for f in findings]
    prompt = ("You explain app security findings to a non-technical founder. For each item, write ONE calm, "
              "plain-English sentence (max 30 words) on what could happen to their users or bill. No jargon, "
              "no fear words like 'breach'. Do not add new problems. Reply with ONLY a JSON array of "
              '{"id": ..., "plain": ...}.\n\n' + json.dumps(items))
    cache_key = hashlib.sha256(f"{provider}|{model}|{prompt}".encode()).hexdigest()   # never includes the key
    try:
        answer = _cache.get(cache_key) or chat(provider, ai["key"], model, prompt)
    except AIError as error:
        hint = " The free AI may be busy; try again later or add your own key." if ai.get("shared") else ""
        return f"AI explanations skipped ({who}): {error}{hint}"
    _cache[cache_key] = answer
    match = re.search(r"\[.*\]", answer, re.S)
    try:
        plain = {x["id"]: x["plain"] for x in json.loads(match.group())} if match else {}
    except (ValueError, KeyError, TypeError):
        plain = {}
    for f in findings:
        if isinstance(plain.get(f["id"]), str):
            f["plain"] = plain[f["id"]]
    return f"Explanations written by {who} ({model})." if plain else \
        "AI explanations skipped: the model's answer could not be read."
