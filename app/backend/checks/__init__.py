"""Rule-based checks: fast, exact, free. They never send anything over the network
(except dependencies.py, which asks the public OSV database about package versions).

The agents (app/backend/agents/) run these first, then use AI to go deeper.
`run_rules` runs all of them at once: used by the command-line tool, the re-test after a fix,
and the tests.
"""
from pathlib import Path

from checks import code_rules, db_rules, secrets
from checks.common import SEVERITIES, finding, list_files, list_shipped_files, sort_findings  # noqa: F401
from checks.intake import describe_stack


def run_rules(root, source_kind="folder"):
    """Every rule check on a code folder. Returns {"stack", "findings"}, worst first."""
    root = Path(root).resolve()
    if not root.is_dir():
        raise FileNotFoundError("Code folder not found.")
    files = list_files(root)
    stack = describe_stack(root, files)
    findings = (secrets.scan(root, files, list_shipped_files(root), stack, source_kind)
                + db_rules.scan(root, files) + code_rules.scan(root, files, stack))
    return {"stack": stack, "findings": sort_findings(findings)}
