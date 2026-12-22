"""One door to every AI model. Agents never talk to a provider directly.

    resolve(ai_from_browser)  -> AIConfig (the user's own key, else Check&Ship's free Groq key, else None)
    chat_model(cfg)           -> a LangChain chat model (ChatAnthropic, or ChatOpenAI for the rest)
    Budget                    -> stops a scan from making too many calls or using too many tokens
    call(model, messages, ...) -> one AI call with a shared limiter, timing, token counts and a log line

Groq, OpenRouter, OpenAI and Gemini all speak the OpenAI chat format, so one class (ChatOpenAI)
with a different base_url serves all four. Anthropic gets its own class.
Retries on rate limits (429) and network errors are done by the provider SDK (max_retries),
which honours the provider's "retry after" hint; those retries appear in the log.
"""
import threading
import time
from dataclasses import dataclass

import ai
from config import settings
from logs import log

BASES = {"groq": "https://api.groq.com/openai/v1", "openrouter": "https://openrouter.ai/api/v1",
         "openai": "https://api.openai.com/v1", "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/"}
_shared_limit = threading.Semaphore(1)   # the free Groq key is shared by everyone: one call at a time
MODEL_FACTORY = None                     # tests put a fake model here


@dataclass
class AIConfig:
    provider: str
    key: str
    model: str
    shared: bool            # True = Check&Ship's free key
    may_train: bool         # provider may train on what we send (needs extra consent for code)

    @property
    def label(self):
        who = "Check&Ship free AI (Groq)" if self.shared else ai.PROVIDERS[self.provider]["name"]
        return f"{who} · {self.model}"


class BudgetExceeded(Exception):
    pass


class Budget:
    """Per-scan spending guard. Shared by all agents of one scan (thread-safe)."""

    def __init__(self, max_calls=60, max_tokens=400_000):
        self.max_calls, self.max_tokens = max_calls, max_tokens
        self.calls = self.tokens_in = self.tokens_out = 0
        self.lock = threading.Lock()

    def take(self):
        with self.lock:
            if self.calls >= self.max_calls or self.tokens_in + self.tokens_out >= self.max_tokens:
                raise BudgetExceeded(f"AI budget for this scan used up ({self.calls} calls, "
                                     f"{self.tokens_in + self.tokens_out} tokens).")
            self.calls += 1

    def add(self, tokens_in, tokens_out):
        with self.lock:
            self.tokens_in += tokens_in
            self.tokens_out += tokens_out

    def summary(self):
        return {"calls": self.calls, "tokens_in": self.tokens_in, "tokens_out": self.tokens_out}


def resolve(user_ai):
    """Pick the model for a scan. Returns (AIConfig or None, reason when None)."""
    if user_ai and user_ai.get("key"):
        key = user_ai["key"].strip()
        provider = user_ai.get("provider") or ai.detect_provider(key)
        model = (user_ai.get("model") or "").strip()
        if provider not in ai.PROVIDERS:
            return None, "Your AI key's provider is not recognised. Pick it in AI settings."
        if not model or not ai.MODEL_ID.match(model) or ".." in model:
            return None, "Choose a valid model in AI settings."
        return AIConfig(provider, key, model, False, ai.PROVIDERS[provider]["may_train"]), ""
    if settings.groq_api_key:
        return AIConfig("groq", settings.groq_api_key, settings.groq_model, True, False), ""
    return None, ("AI agents are off: you have not added an AI key in AI settings, and this server has no free "
                  "AI key (GROQ_API_KEY is empty).")


def chat_model(cfg):
    if MODEL_FACTORY:
        return MODEL_FACTORY(cfg)
    if cfg.provider == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model=cfg.model, api_key=cfg.key, max_tokens=8000, max_retries=4, timeout=120)
    from langchain_openai import ChatOpenAI
    extra = {"default_headers": {"X-Title": "Check&Ship"}} if cfg.provider == "openrouter" else {}
    return ChatOpenAI(model=cfg.model, api_key=cfg.key, base_url=BASES[cfg.provider], max_retries=4, timeout=120,
                      temperature=0, **extra)


def call(model, messages, cfg, budget, agent, config=None):
    """One AI call. Logs provider, model, tokens, time and which tools the model asked for."""
    budget.take()
    started = time.time()
    lock = _shared_limit if cfg.shared else None
    if lock:
        lock.acquire()
    try:
        answer = model.invoke(messages, config=config)
    except Exception as error:
        log("llm").warning("%s %s/%s failed after %dms: %s", agent, cfg.provider, cfg.model,
                           (time.time() - started) * 1000, short_error(error))
        raise
    finally:
        if lock:
            lock.release()
    usage = getattr(answer, "usage_metadata", None) or {}
    tin, tout = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
    budget.add(tin, tout)
    asked = ", ".join(tc["name"] for tc in (getattr(answer, "tool_calls", None) or [])) or "text answer"
    log("llm").info("%s %s/%s in=%d out=%d %dms -> %s", agent, cfg.provider, cfg.model, tin, tout,
                    (time.time() - started) * 1000, asked)
    return answer


def short_error(error):
    """A one-line, user-safe description of a provider error."""
    text = str(error)
    status = getattr(error, "status_code", None) or getattr(getattr(error, "response", None), "status_code", None)
    known = {401: "the AI key was rejected", 403: "the AI key has no access to this model",
             404: "model not found", 413: "the request was too large for this model",
             429: "rate limit or free quota reached", 400: "the provider refused the request"}
    if status in known:
        return f"{known[status]} (HTTP {status})"
    if "tool" in text.lower() and ("support" in text.lower() or "not available" in text.lower()):
        return "this model cannot use tools; pick another model"
    return type(error).__name__ + (": " + text[:160] if text else "")
