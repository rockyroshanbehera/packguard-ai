"""Pydantic models and the overall-verdict logic."""
from typing import Literal, Optional
from pydantic import BaseModel

Status = Literal["PASS", "FAIL", "NEEDS_REVIEW"]

class Finding(BaseModel):
    id: int = 0
    rule_id: str
    title: str
    severity: Literal["critical", "major", "minor"]
    status: Status
    confidence: float
    summary: str
    expected: str = ""
    observed: str = ""
    evidence: Optional[str] = None
    bbox: Optional[list[float]] = None  # x, y, w, h normalised 0-1
    suggested_fix: str = ""
    downgrade_reason: Optional[str] = None
    deterministic: bool = True
    absence: bool = False
    evidence_ocr_conf: Optional[float] = None
    checked_by: Literal["code", "llm"] = "code"
    reviewer_decision: Optional[str] = None

class CheckReport(BaseModel):
    artwork: str
    mode: str
    findings: list[Finding]
    counts: dict[str, int]
    verdict: Literal["READY", "NOT_READY", "REVIEW_REQUIRED"]

def overall_verdict(fs: list[Finding]) -> str:
    """Critical/major FAIL -> NOT_READY; else any NEEDS_REVIEW -> REVIEW_REQUIRED; else READY."""
    if any(f.status == "FAIL" and f.severity != "minor" for f in fs):
        return "NOT_READY"
    return "REVIEW_REQUIRED" if any(f.status != "PASS" for f in fs) else "READY"
