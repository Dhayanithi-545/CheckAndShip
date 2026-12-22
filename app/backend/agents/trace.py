"""The flight recorder: what each agent saw and did, for the live "Agent trace" page.

Every scan gets one Tracer. It writes events to the `traces` collection as they happen:

    kind   what
    step   a pipeline step started / finished (intake, scout, secrets, ...)
    llm    one AI call: the messages sent (last few), the answer, tool calls asked for, tokens, time
    tool   one tool call: name, arguments, result (shortened)
    note   a decision worth seeing: "verifier dropped X because ...", "budget used up", ...

It is a LangChain callback handler, so AI and tool calls are captured automatically when the
Tracer is passed in `config={"callbacks": [tracer]}`. Steps and notes are added by our code.
All text is masked (no secret values) and shortened before it is stored. Events are deleted
after 14 days (db.TRACE_DAYS).
"""
import json
import threading
import time
from datetime import datetime, timezone

from langchain_core.callbacks import BaseCallbackHandler

from checks.common import mask
from db import get_store, trace_expiry

MAX_TEXT = 6000


def short(value, limit=MAX_TEXT):
    text = value if isinstance(value, str) else json.dumps(value, default=str, ensure_ascii=False)
    text = mask(text)
    return text if len(text) <= limit else text[:limit] + f"\n… [{len(text) - limit} more characters]"


def message_text(message):
    content = getattr(message, "content", message)
    if isinstance(content, list):   # Anthropic-style content blocks
        content = "\n".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return str(content or "")


class Tracer(BaseCallbackHandler):
    raise_error = False   # a tracing problem must never break a scan

    def __init__(self, scan_id):
        self.scan_id = scan_id
        self.seq = 0
        self.lock = threading.Lock()
        self.open = {}    # run_id -> (event id, start time)

    # ---------- writing ----------

    def add(self, agent, kind, name, status="done", input=None, output=None, ms=0, **extra):
        with self.lock:
            self.seq += 1
            seq = self.seq
        event = {"id": f"{self.scan_id}-{seq}", "scan_id": self.scan_id, "seq": seq, "agent": agent, "kind": kind,
                 "name": name, "status": status, "input": short(input) if input is not None else "",
                 "output": short(output) if output is not None else "", "ms": int(ms),
                 "at": datetime.now(timezone.utc).isoformat(), "expires_at": trace_expiry(), **extra}
        try:
            get_store().insert("traces", event)
        except Exception:
            pass
        return event["id"]

    def finish(self, event_id, **changes):
        changes = {k: (short(v) if k in ("input", "output") else v) for k, v in changes.items()}
        with self.lock:
            self.seq += 1
            changes["seq"] = self.seq          # moved to the end, so pollers see the update
        try:
            get_store().update("traces", {"id": event_id}, changes)
        except Exception:
            pass

    def note(self, agent, text, **extra):
        return self.add(agent, "note", text[:200], output=text, **extra)

    # ---------- LangChain callbacks ----------

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        agent = (metadata or {}).get("agent", "?")
        msgs = messages[0] if messages else []
        shown = [{"role": getattr(m, "type", "?"), "text": message_text(m)[:2500]} for m in msgs[-4:]]
        model = (metadata or {}).get("ls_model_name") or (serialized or {}).get("kwargs", {}).get("model", "")
        eid = self.add(agent, "llm", f"AI call ({len(msgs)} messages)", status="running", input=shown,
                       model=model, tokens_in=0, tokens_out=0)
        self.open[run_id] = (eid, time.time())

    def on_llm_end(self, response, *, run_id, **kwargs):
        eid, started = self.open.pop(run_id, (None, time.time()))
        if not eid:
            return
        try:
            gen = response.generations[0][0]
            msg = gen.message
            calls = [{"tool": tc["name"], "args": tc["args"]} for tc in (getattr(msg, "tool_calls", None) or [])]
            usage = getattr(msg, "usage_metadata", None) or {}
            text = message_text(msg)
        except (IndexError, AttributeError):
            calls, usage, text = [], {}, ""
        self.finish(eid, status="done", ms=int((time.time() - started) * 1000),
                    output={"text": text[:3000], "tool_calls": calls} if calls else text,
                    tokens_in=usage.get("input_tokens", 0), tokens_out=usage.get("output_tokens", 0),
                    name="AI call → " + (", ".join(c["tool"] for c in calls) if calls else "answer"))

    def on_llm_error(self, error, *, run_id, **kwargs):
        eid, started = self.open.pop(run_id, (None, time.time()))
        if eid:
            self.finish(eid, status="failed", ms=int((time.time() - started) * 1000), output=str(error)[:500])

    def on_tool_start(self, serialized, input_str, *, run_id, metadata=None, inputs=None, **kwargs):
        agent = (metadata or {}).get("agent", "?")
        name = (serialized or {}).get("name", "tool")
        args = inputs if inputs is not None else input_str
        label = {"read_file": "read", "list_files": "list", "search": "search"}.get(name, name)
        arg_text = " ".join(str(v) for v in (args.values() if isinstance(args, dict) else [args]) if v not in ("", 0, None))
        eid = self.add(agent, "tool", f"{label} {arg_text}"[:160], status="running", input=args, tool=name)
        self.open[run_id] = (eid, time.time())

    def on_tool_end(self, output, *, run_id, **kwargs):
        eid, started = self.open.pop(run_id, (None, time.time()))
        if eid:
            self.finish(eid, status="done", ms=int((time.time() - started) * 1000),
                        output=getattr(output, "content", output))

    def on_tool_error(self, error, *, run_id, **kwargs):
        eid, started = self.open.pop(run_id, (None, time.time()))
        if eid:
            self.finish(eid, status="failed", ms=int((time.time() - started) * 1000), output=str(error)[:500])


def langfuse_handler():
    """Langfuse callback for dev runs (None in prod or when keys are missing). See config.langfuse_on."""
    from config import settings
    if not settings.langfuse_on:
        return None
    import os
    os.environ.setdefault("LANGFUSE_PUBLIC_KEY", settings.langfuse_public_key)
    os.environ.setdefault("LANGFUSE_SECRET_KEY", settings.langfuse_secret_key)
    os.environ.setdefault("LANGFUSE_HOST", settings.langfuse_host)
    os.environ.setdefault("LANGFUSE_BASE_URL", settings.langfuse_host)
    try:
        from langfuse.langchain import CallbackHandler
        return CallbackHandler()
    except Exception:
        return None


def flush_langfuse():
    try:
        from langfuse import get_client
        get_client().flush()
    except Exception:
        pass


def read_events(scan_id, after=0):
    events = get_store().find("traces", {"scan_id": scan_id}, sort="seq", desc=False)
    for e in events:
        e.pop("expires_at", None)
    return [e for e in events if e.get("seq", 0) > after]
