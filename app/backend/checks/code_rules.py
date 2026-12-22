"""Rule check: risky patterns in server code (AI endpoints, payment webhooks, auth, injection).

These are quick pattern matches. Exact ones get confidence "high". Heuristic ones get
"medium", and the Verifier agent re-reads the code to keep, lower or drop them.
The App-security agent goes deeper by following each request from route to database.
"""
import re

from checks.common import CODE_SUFFIXES, finding, line_of, line_text, read, rel
from checks.intake import file_kind

AGENT = "app_security"
CHECK = "code review"
AI_HOSTS = ("api.openai.com", "api.anthropic.com", "generativelanguage.googleapis.com", "api.groq.com", "openrouter.ai")
AI_SDK_CALLS = ("chat.completions.create", "messages.create", "generatecontent(", "responses.create")
AUTH_MARKERS = ("getuser", "getclaims", "verifyidtoken", "jwt.verify", "getserversession", "auth()", "currentuser",
                "requireauth", "authenticate", "isauthenticated", "protect", "verifytoken", "depends(get_current_user",
                "login_required", "authmiddleware", "req.user", "request.user")
LIMIT_MARKERS = ("ratelimit", "rate_limit", "rate-limit", "quota", "budget", "max_requests", "usage_limit", "slowapi",
                 "limiter", "throttle")
WEBHOOK_VERIFY = ("constructevent", "verifyheader", "stripe-signature", "webhooks.verify", "x-hub-signature",
                  "construct_event", "stripe_signature")

# (id, regex, severity, confidence, title, why, fix)   applied to server files, line by line context
PATTERNS = [
    ("jwt-fallback", r"(?:JWT_SECRET|SECRET_KEY|TOKEN_SECRET|SESSION_SECRET)[\w'\"\]]*\s*(?:\|\||\?\?|or)\s*['\"][^'\"]{1,64}['\"]",
     "high", "high", "Login tokens fall back to a secret written in the code",
     "If the setting is missing in production, anyone who reads this code can create valid login tokens for any user.",
     "Remove the fallback value and stop the server at start-up when the secret is not set."),
    ("cors-any-credentials", r"origin\s*:\s*(?:['\"]\*['\"]|true)[^\n]{0,80}credentials\s*:\s*true|credentials\s*:\s*true[^\n]{0,80}origin\s*:\s*(?:['\"]\*['\"]|true)|allow_origins\s*=\s*\[\s*['\"]\*['\"]\s*\][^\n]{0,200}allow_credentials\s*=\s*True",
     "high", "medium", "Any website can make logged-in requests to this API (CORS)",
     "Another site can call your API with your visitors' cookies and read the answers.",
     "Allow only your own frontend address in the CORS settings."),
    ("eval-input", r"\b(?:eval|exec|Function)\s*\([^)]*\b(?:req|request)\.(?:body|query|params|args|form|json)",
     "critical", "medium", "Code from the request is run as a program",
     "Anyone can send code that runs on your server.", "Never pass request data to eval/exec; parse it instead."),
    ("shell-input", r"(?:child_process|exec|execSync|spawn|subprocess\.\w+|os\.system)\s*\([^)]*\b(?:req|request)\.(?:body|query|params|args|form)",
     "critical", "medium", "Request data is passed to a shell command",
     "Someone can add extra commands and take over the server.", "Pass arguments as a list and validate them; never build shell strings from input."),
    ("nosql-body", r"\.(?:find|findOne|updateOne|deleteOne|deleteMany|updateMany|findOneAndUpdate)\(\s*(?:req|request)\.(?:body|query)\s*[,)]",
     "high", "medium", "The database query is the raw request body",
     "A user can send operators like {\"$ne\": null} and read or change other users' records.",
     "Build the query from checked fields only, and always include the logged-in user's id."),
    ("sql-concat", r"(?:execute|query|raw)\(\s*[f]?['\"`][^'\"`]*(?:SELECT|INSERT|UPDATE|DELETE)[^'\"`]*(?:\$\{|['\"`]\s*\+|\{[a-z_]+\})",
     "high", "medium", "An SQL query is built by joining text with user input",
     "Someone can change the query and read or delete data (SQL injection).", "Use parameterised queries (placeholders)."),
    ("debug-on", r"app\.run\([^)]*debug\s*=\s*True|DEBUG\s*=\s*True\b",
     "medium", "medium", "Debug mode is switched on",
     "Error pages can show code, settings and secrets to anyone.", "Turn debug off in production (read it from an environment variable)."),
    ("tls-off", r"rejectUnauthorized\s*:\s*false|verify\s*=\s*False|NODE_TLS_REJECT_UNAUTHORIZED\s*=\s*['\"]?0",
     "medium", "high", "HTTPS certificate checks are switched off",
     "Someone on the network can read or change traffic between your server and other services.",
     "Remove the option; fix the certificate problem instead."),
]
BROWSER_PATTERNS = [
    ("html-inject", r"dangerouslySetInnerHTML\s*=\s*\{\{\s*__html\s*:\s*(?!DOMPurify)[^}]+\}|\.innerHTML\s*=\s*(?!['\"`])[\w.]+|v-html\s*=",
     "medium", "medium", "Text is inserted into the page as raw HTML",
     "If that text can come from a user, they can run scripts in other users' browsers (XSS).",
     "Render it as text, or clean it with DOMPurify first."),
    ("token-localstorage", r"localStorage\.setItem\(\s*['\"](?:token|access_token|jwt|authToken|auth_token)['\"]",
     "low", "high", "The login token is kept in localStorage",
     "Any script injected into the page can read it and log in as the user.",
     "Prefer an HttpOnly cookie for the session, and keep tight XSS protections."),
]


def scan(root, files, stack):
    found = []
    parts = stack.get("parts", [])
    for path in files:
        if path.suffix.lower() not in CODE_SUFFIXES:
            continue
        where = rel(root, path)
        if re.search(r"(^|/)(tests?|__tests__|spec|e2e|fixtures|examples?|docs)/|\.(test|spec)\.", where):
            continue
        kind = file_kind(where, parts)
        text = read(path)
        low = text.lower()
        if kind != "browser":
            calls_ai = any(h in low for h in AI_HOSTS) or any(c in low for c in AI_SDK_CALLS)
            if calls_ai and re.search(r"(app|router)\.(post|get|put)\(|@(app|router)\.(post|get)|export (async )?function (post|get|handler)|serve\(|def \w+\(request|deno\.serve", low):
                if not any(m in low for m in AUTH_MARKERS):
                    found.append(finding(f"ai-open:{where}", CHECK, "high",
                                         f"The AI endpoint in {where} can be used without logging in",
                                         "Anyone can call it in a loop and run up your AI bill.",
                                         "Check the user's login at the top of the function, then add a per-user daily limit.",
                                         agent=AGENT, file=where, confidence="medium"))
                elif not any(m in low for m in LIMIT_MARKERS):
                    found.append(finding(f"ai-nocap:{where}", CHECK, "medium",
                                         f"The AI endpoint in {where} has no spending cap",
                                         "One user can make unlimited AI calls on your account.",
                                         "Add a per-user daily limit and a monthly budget alert.",
                                         agent=AGENT, file=where, confidence="medium"))
            if "webhook" in where.lower() + low and "stripe" in low and not any(m in low for m in WEBHOOK_VERIFY):
                found.append(finding(f"webhook:{where}", CHECK, "high",
                                     f"The payment webhook in {where} does not check Stripe's signature",
                                     "Anyone can send a fake 'payment succeeded' message and get paid features free.",
                                     "Verify the `stripe-signature` header with `stripe.webhooks.constructEvent` before "
                                     "trusting the event.", agent=AGENT, file=where))
        for pid, pattern, sev, conf, title, why, fix in (PATTERNS if kind != "browser" else []) + BROWSER_PATTERNS:
            for m in re.finditer(pattern, text, re.I if pid != "debug-on" else 0):
                line = line_of(text, m.start())
                found.append(finding(f"{pid}:{where}:{line}", CHECK, sev, f"{title} ({where}:{line})", why, fix,
                                     agent=AGENT, file=where, line=line, evidence=line_text(text, line), confidence=conf))
                break   # one finding per pattern per file is enough
    return found
