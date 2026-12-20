"""The two-user test: can test user A (or a visitor) read or change test user B's rows?

This is the ONLY part of the app that sends requests to a database.
It refuses to run unless a signed scope file allows this exact staging project.
There is no flag to skip that check, on purpose.
"""
import json
import os
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from urllib.parse import quote, urlparse

from audit import finding

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: it could send our request to a host that is not in the scope."""

    def redirect_request(self, *args, **kwargs):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)

REQUIRED_FIELDS = ("client", "project_url", "environment", "signed_by", "signed_on",
                   "valid_until", "tests", "allowed_hosts", "tables")


def load_scope(scope_path):
    """Read a signed scope file (used by the command line). Raises PermissionError if missing."""
    path = Path(scope_path)
    if not path.is_file():
        raise PermissionError(f"No signed scope file at {path}. Active tests need written permission.")
    return require_permission(json.loads(path.read_text(encoding="utf-8")))


def require_permission(scope, test_name="two-user"):
    """Check the scope really allows this test. Raises PermissionError if not."""
    missing = [f for f in REQUIRED_FIELDS if not scope.get(f)]
    if missing:
        raise PermissionError(f"Scope file is missing: {', '.join(missing)}")
    if scope["environment"] != "staging":
        raise PermissionError("Scope environment must be 'staging'. We never test production.")
    if test_name not in scope["tests"]:
        raise PermissionError(f"The scope does not allow the '{test_name}' test.")
    if not (date.fromisoformat(scope["signed_on"]) <= date.today() <= date.fromisoformat(scope["valid_until"])):
        raise PermissionError("Today is outside the time window in the scope file.")
    if urlparse(scope["project_url"]).netloc not in scope["allowed_hosts"]:
        raise PermissionError("The project URL is not in allowed_hosts.")
    return scope


class Client:
    """Sends requests only to allowed hosts, with a request budget, a pause, and a full log."""

    def __init__(self, scope, api_key):
        self.base = scope["project_url"].rstrip("/")
        self.allowed = set(scope["allowed_hosts"])
        self.budget = int(scope.get("max_requests", 200))
        self.api_key = api_key
        self.log = []

    def call(self, who, method, path, token=None, body=None, prefer=None):
        if urlparse(self.base + path).netloc not in self.allowed:
            raise PermissionError("Blocked: host not in allowed_hosts.")
        if self.budget <= 0:
            raise RuntimeError("Request budget used up. Raise max_requests in the scope file if needed.")
        self.budget -= 1
        headers = {"apikey": self.api_key, "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if prefer:
            headers["Prefer"] = prefer
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with _OPENER.open(request, timeout=20) as response:
                status, payload = response.status, json.loads(response.read() or b"null")
        except urllib.error.HTTPError as error:
            status, payload = error.code, None
            error.close()
        except (urllib.error.URLError, TimeoutError, ValueError):
            raise RuntimeError("Could not reach the project (or it sent an unexpected answer).") from None
        time.sleep(0.2)   # be gentle with the client's staging project
        rows = len(payload) if isinstance(payload, list) else 0
        self.log.append({"who": who, "method": method, "path": path, "status": status, "rows": rows})
        return status, payload

    def sign_in(self, who, email, password):
        status, data = self.call(who, "POST", "/auth/v1/token?grant_type=password",
                                 body={"email": email, "password": password})
        if status != 200 or not data:
            raise RuntimeError(f"Could not sign in test user {who} (status {status}).")
        return data["access_token"], data["user"]["id"]


def test_table(client, table, owner_col, user_a, user_b):
    """Run the three checks on one table. Returns findings for every hole that is really open."""
    name, found = table, []
    token_a, _ = user_a
    token_b, id_b = user_b
    rows_of_b = f"/rest/v1/{name}?select=*&{owner_col}=eq.{quote(id_b)}"
    _, b_rows = client.call("B", "GET", rows_of_b + "&limit=5", token=token_b)
    if not b_rows:
        client.log.append({"who": "-", "method": "SKIP", "path": name, "status": 0,
                           "rows": 0, "note": "user B has no rows here; add one row for B and re-run"})
        return found

    _, rows = client.call("visitor", "GET", f"/rest/v1/{name}?select=*&limit=50")
    if rows:
        f = finding(f"live-anon:{name}", "two-user test", "critical",
                    f"A visitor who is not logged in can read the '{name}' table",
                    "Anyone on the internet with your public key can download this data.",
                    f"Turn on RLS for '{name}' and allow reads only to the row owner.")
        f["proof"] = f"With only the public key (no login), we asked for '{name}' and got {len(rows)} rows back."
        found.append(f)

    _, rows = client.call("A", "GET", rows_of_b, token=token_a)
    if rows:
        f = finding(f"live-read:{name}", "two-user test", "critical",
                    f"User A can read user B's rows in '{name}'",
                    "Any user of your app can see other users' private data.",
                    f"Change the select policy on '{name}' to `(select auth.uid()) = {owner_col}`.")
        f["proof"] = f"Logged in as test user A, we asked for test user B's rows in '{name}' and got {len(rows)} rows back."
        found.append(f)

    # No-op update: sets B's owner column to the value it already has, so no data changes.
    _, rows = client.call("A", "PATCH", rows_of_b, token=token_a, body={owner_col: id_b}, prefer="return=representation")
    if rows:
        f = finding(f"live-update:{name}", "two-user test", "critical",
                    f"User A can change user B's rows in '{name}'",
                    "Any user of your app can edit other users' data.",
                    f"Add an update policy on '{name}' with `using` and `with check` set to `(select auth.uid()) = {owner_col}`.")
        f["proof"] = (f"Logged in as test user A, we sent a harmless update to test user B's rows in '{name}' "
                      f"and the database accepted it for {len(rows)} rows.")
        found.append(f)
    return found


def verify_ownership(client, expected_token):
    """Proof the person owns the project: only an owner can create this function in their database."""
    status, answer = client.call("owner check", "POST", "/rest/v1/rpc/checkandship_verify", body={})
    if status != 200 or answer != expected_token:
        raise PermissionError("Ownership check failed. Run the verification SQL in this project's SQL editor first.")


def credentials_from_env():
    """Command-line use: keys and passwords come from environment variables (.env) only."""
    names = {"anon_key": "SUPABASE_ANON_KEY", "a_email": "TEST_USER_A_EMAIL", "a_password": "TEST_USER_A_PASSWORD",
             "b_email": "TEST_USER_B_EMAIL", "b_password": "TEST_USER_B_PASSWORD"}
    creds = {k: os.environ.get(v, "") for k, v in names.items()}
    if missing := [names[k] for k, v in creds.items() if not v]:
        raise RuntimeError(f"Set these environment variables first (see .env.example): {', '.join(missing)}")
    return creds


def run_two_user_test(scope, creds, ownership_token=None):
    """Full test. `scope` must pass require_permission. Credentials are used in memory only."""
    scope = require_permission(scope)
    client = Client(scope, creds["anon_key"])
    if ownership_token:
        verify_ownership(client, ownership_token)
    user_a = client.sign_in("A", creds["a_email"], creds["a_password"])
    user_b = client.sign_in("B", creds["b_email"], creds["b_password"])
    findings = []
    for table in scope["tables"]:
        findings += test_table(client, table["name"], table["owner_column"], user_a, user_b)
    return {"project": scope["project_url"], "client": scope["client"], "findings": findings, "requests": client.log}
