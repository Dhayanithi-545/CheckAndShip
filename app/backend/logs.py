"""Logging for the whole backend: terminal + a rotating file (app/data/logs/checkandship.log).

Every line looks like:
    12:01:09 INFO  llm    9f3c2a1b  scout groq/openai/gpt-oss-120b in=3410 out=612 2210ms
    time     level area   scan id   message

Areas: api (web requests), scan (job steps), agent (agent decisions), llm (AI calls),
tool (agent tool calls), http (outgoing requests: GitHub, OSV, AI providers), db, app.

Use it like this:
    from logs import log
    log("scan").info("intake start source=%s", label)

The scan id is added automatically inside a scan (set with `scan_context(scan_id)`).
A safety filter masks anything that looks like a key, token or password before it is written.
"""
import contextvars
import logging
import re
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler

_scan_id = contextvars.ContextVar("scan_id", default="-")
SECRET_RE = re.compile(
    r"(?<![A-Za-z0-9_])(sb_secret_|sk_live_|sk_test_|rk_live_|sk-ant-|sk-or-|sk-proj-|sk-|gsk_|gh[pousr]_|AKIA|AIza|xox[baprs]-|eyJ)"
    r"[A-Za-z0-9_.\-]{6,}"
    r"|(?<=://)[^/\s:@]+:[^/\s@]+(?=@)")   # user:password@ inside connection strings


def mask(text):
    """Hide secret-looking values. Keeps the first 4 characters so a human can tell which key it was."""
    return SECRET_RE.sub(lambda m: m.group(0)[:4] + "…[masked]", str(text))


class _ContextFilter(logging.Filter):
    def filter(self, record):
        record.scan = _scan_id.get()[:8]
        record.area = record.name.removeprefix("csh.") if record.name.startswith("csh.") else _area_for(record.name)
        if record.args:
            record.msg, record.args = record.getMessage(), None
        record.msg = mask(record.msg)
        return True


def _area_for(name):
    return {"httpx": "http", "openai": "llm", "anthropic": "llm", "langfuse": "trace"}.get(name.split(".")[0], name[:6])


_configured = False


def setup(level="INFO", log_dir=None):
    """Call once at start-up. Safe to call again (does nothing the second time)."""
    global _configured
    if _configured:
        return
    _configured = True
    fmt = logging.Formatter("%(asctime)s %(levelname)-5s %(area)-6s %(scan)-8s  %(message)s", "%H:%M:%S")
    handlers = [logging.StreamHandler()]
    if log_dir:
        log_dir.mkdir(parents=True, exist_ok=True)
        handlers.append(RotatingFileHandler(log_dir / "checkandship.log", maxBytes=2_000_000, backupCount=5,
                                            encoding="utf-8"))
    for h in handlers:
        h.setFormatter(fmt)
        h.addFilter(_ContextFilter())
    ours = logging.getLogger("csh")
    ours.setLevel(level)
    ours.handlers = handlers
    ours.propagate = False
    # Library loggers we want to see: every HTTP call to AI providers (httpx) and SDK retries.
    for name in ("httpx", "openai", "anthropic"):
        lib = logging.getLogger(name)
        lib.setLevel(logging.INFO if name == "httpx" else logging.WARNING if level != "DEBUG" else logging.DEBUG)
        lib.handlers = handlers
        lib.propagate = False
    logging.getLogger("openai._base_client").setLevel(logging.INFO)   # "Retrying request ... in 4s" lines


def log(area):
    return logging.getLogger(f"csh.{area}")


@contextmanager
def scan_context(scan_id):
    """Everything logged inside this block carries the scan id."""
    token = _scan_id.set(scan_id or "-")
    try:
        yield
    finally:
        _scan_id.reset(token)


def set_scan(scan_id):
    """For worker threads: tag this thread's log lines with the scan id."""
    _scan_id.set(scan_id or "-")
