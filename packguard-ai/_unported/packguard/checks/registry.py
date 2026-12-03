"""Maps rule.check_type -> checker function."""
from __future__ import annotations

from typing import Callable

from ..schemas import Finding, Rule
from . import deterministic as d
from .context import CheckContext
from .llm_judgment import check_llm

REGISTRY: dict[str, Callable[[Rule, CheckContext], list[Finding]]] = {
    "deterministic_presence": d.check_presence,
    "deterministic_match": d.check_match,
    "deterministic_font_size": d.check_font_size,
    "deterministic_color": d.check_color,
    "deterministic_logo": d.check_logo,
    "llm_judgment": check_llm,
}


def run_rule(rule: Rule, ctx: CheckContext) -> list[Finding]:
    """Dispatch one rule; any checker crash becomes NEEDS_REVIEW instead of killing the run."""
    from .context import make_finding
    try:
        return REGISTRY[rule.check_type](rule, ctx)
    except Exception as e:  # defensive: one broken rule must not hide the others
        return [make_finding(rule, "NEEDS_REVIEW", 0.2, f"Check failed to run ({type(e).__name__}).", f"{e}", fix="Review manually.")]
