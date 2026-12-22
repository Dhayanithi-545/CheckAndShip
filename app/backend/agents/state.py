"""The shared notebook every agent reads from and writes to (LangGraph "state").

LangGraph passes this dict from step to step. Each step returns ONLY the keys it changed.
Keys marked `Annotated[list, add]` are *merged*: when five specialists run in parallel and
each returns {"findings": [...]}, LangGraph concatenates the lists instead of overwriting.

Also here: the Pydantic shapes the AI must answer in. Asking the model to "call the submit
tool with this shape" gives us checked, typed answers instead of free text we must guess at.
"""
from operator import add
from typing import Annotated, Literal, Optional, TypedDict

from pydantic import BaseModel, Field


class ScanState(TypedDict, total=False):
    scan_id: str
    user_id: str
    name: str
    mode: str                      # "fix" (write fixes + re-test) or "check"
    source: dict                   # {"kind": "zip"|"github", "label": ..., "zip_path"|"url": ...}
    work_dir: str                  # temp folder, deleted after the scan
    root: str                      # the unpacked code
    use_ai: bool                   # AI allowed for this scan (consent given + a model available)
    ai_reason: str                 # why AI is off, shown in the report
    stack: dict                    # facts found by rules (languages, frameworks, parts, ...)
    intake_stats: dict             # files extracted / skipped while unzipping
    repo_map: dict                 # the Scout's map: summary, entry points, focus files per specialist
    quality: dict                  # numbers from the quality check (duplication, complexity, tests, coverage)
    dependencies: dict             # numbers from the dependency check
    findings: Annotated[list, add]             # every finding from every specialist
    dropped: Annotated[list, add]              # findings the verifier threw out, with the reason
    agents: Annotated[list, add]               # one summary per agent: name, status, note, ms, counts
    verified: list                 # the verifier's final list (replaces, not merged)
    result: dict                   # the final report content (built by the report step)


# ---------- answer shapes for the AI (the "submit" tool) ----------

Severity = Literal["critical", "high", "medium", "low"]


class AgentFinding(BaseModel):
    title: str = Field(description="Short title, plain English, max 15 words")
    severity: Severity
    file: str = Field(description="Path relative to the repo root, exactly as shown by list_files")
    line_start: int = Field(description="First line of the evidence (1-based)")
    line_end: int = Field(description="Last line of the evidence")
    evidence: str = Field(description="Exact quote of the code lines, copied from read_file (without line numbers)")
    why: str = Field(description="What could go wrong, one or two sentences")
    fix: str = Field(description="Concrete fix, one or two sentences")


class RuleReview(BaseModel):
    id: str = Field(description="The id of the rule finding you reviewed")
    action: Literal["keep", "lower", "drop"]
    severity: Optional[Severity] = Field(default=None, description="New severity when action is 'lower'")
    reason: str = Field(description="One sentence why")


class SpecialistReport(BaseModel):
    """Submit your final answer with this tool."""
    findings: list[AgentFinding] = Field(default_factory=list, description="New problems you proved")
    reviews: list[RuleReview] = Field(default_factory=list, description="Your verdicts on the rule findings you were given")
    notes: str = Field(default="", description="One or two sentences on what you looked at")


class FocusFile(BaseModel):
    path: str
    reason: str


class RepoMap(BaseModel):
    """Submit the repository map with this tool."""
    summary: str = Field(description="Two or three sentences: what the app does and how it is built")
    entry_points: list[str] = Field(default_factory=list, description="Files that receive requests (routes, handlers, functions)")
    data_stores: list[str] = Field(default_factory=list, description="Databases/storage used and where they are accessed")
    auth: str = Field(default="", description="How login works and where it is checked")
    focus_secrets: list[FocusFile] = Field(default_factory=list)
    focus_access_control: list[FocusFile] = Field(default_factory=list)
    focus_app_security: list[FocusFile] = Field(default_factory=list)
    focus_quality: list[FocusFile] = Field(default_factory=list)


class Verdict(BaseModel):
    id: str
    action: Literal["keep", "lower", "drop"]
    severity: Optional[Severity] = None
    confidence: Literal["high", "medium", "low"]
    reason: str


class VerifierReport(BaseModel):
    """Submit your verdicts with this tool."""
    verdicts: list[Verdict] = Field(default_factory=list)


class PlainItem(BaseModel):
    id: str
    plain: str = Field(description="One calm sentence on what could happen to users or the bill (max 30 words)")


class WriterReport(BaseModel):
    """Submit the plain-English report with this tool."""
    headline: str = Field(description="One sentence: the single biggest risk")
    actions: list[str] = Field(default_factory=list, description="Top 3 actions, most important first")
    items: list[PlainItem] = Field(default_factory=list)
