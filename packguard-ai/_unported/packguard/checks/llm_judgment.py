"""LLM checks for fuzzy rules (claims) and the optional skeptic second pass."""
from __future__ import annotations

import json
import re

from .. import config
from ..llm_client import LLMUnavailable
from ..prompts import JUDGE, SKEPTIC
from ..schemas import Finding, JudgmentResponse, Rule, SkepticResponse
from .context import CheckContext, make_finding


def _lines(ctx: CheckContext) -> str:
    return "\n".join(f"- {b.text}" for b in ctx.art.text_blocks)


def _claims(ctx: CheckContext) -> list[str]:
    return list(ctx.field("claims") or []) or [b.text for b in ctx.blocks("claim")]


def check_llm(rule: Rule, ctx: CheckContext) -> list[Finding]:
    """Ask the LLM for strict JSON {status, confidence, evidence_quote, explanation, suggested_fix}."""
    claims = _claims(ctx)
    prompt = JUDGE.format(rule_id=rule.id, rule_text=rule.text, focus=rule.params.get("focus", "general"), lines=_lines(ctx),
                          claims=json.dumps(claims, ensure_ascii=False), approved=json.dumps(ctx.approved, ensure_ascii=False))
    try:
        r: JudgmentResponse = ctx.llm.call_json("judge", rule.id, prompt, JudgmentResponse, image=ctx.img)
    except (LLMUnavailable, AttributeError) as e:
        return [_fallback(rule, ctx, claims, str(e))]
    return [make_finding(rule, r.status, r.confidence, _summary(rule, r), r.explanation, evidence_text=r.evidence_quote,
                         expected="Compliant with " + rule.id, observed=r.evidence_quote or "(no relevant text)",
                         fix=r.suggested_fix or ("None" if r.status == "PASS" else ""), by="llm")]


def _summary(rule: Rule, r: JudgmentResponse) -> str:
    q = f"“{r.evidence_quote}”" if r.evidence_quote else "no relevant text"
    return {"PASS": f"No issue found for {rule.id}.", "FAIL": f"{q} violates {rule.id}.",
            "NEEDS_REVIEW": f"{q} needs a human decision under {rule.id}."}[r.status]


def _fallback(rule: Rule, ctx: CheckContext, claims: list[str], err: str) -> Finding:
    """No AI available: keyword scan, always routed to a human, never a FAIL."""
    hit = next((c for c in claims if any(w in c.lower() for w in config.BANNED_CLAIM_WORDS)), None)
    if rule.params.get("focus") == "banned_claims" and hit:
        blk = next((b for b in ctx.blocks("claim") if hit.lower()[:20] in b.text.lower()), None)
        return make_finding(rule, "NEEDS_REVIEW", 0.5, f"Keyword match on “{hit}”; AI judgment unavailable.",
                            "A prohibited-claim keyword is present but no AI judgment could be made offline, so a human must decide.",
                            expected="No unsubstantiated claims", observed=hit, block=blk, fix="Remove or substantiate the claim.")
    if not claims:
        return make_finding(rule, "PASS", 0.6, "No claims found on the pack.", "Nothing to judge.", expected="n/a", observed="No claims")
    return make_finding(rule, "NEEDS_REVIEW", 0.4, "AI judgment unavailable for this rule.", f"Reason: {err[:120]}",
                        expected="Compliant with " + rule.id, observed="; ".join(claims)[:100], fix="Review manually.")


def skeptic_review(f: Finding, rule: Rule, ctx: CheckContext) -> Finding:
    """Second-pass verifier: if it can plausibly refute an LLM FAIL, downgrade to NEEDS_REVIEW."""
    prompt = SKEPTIC.format(rule_id=rule.id, rule_text=rule.text, quote=f.evidence_text, explanation=f.explanation, lines=_lines(ctx),
                            approved=json.dumps(ctx.approved, ensure_ascii=False))
    try:
        r: SkepticResponse = ctx.llm.call_json("skeptic", rule.id, prompt, SkepticResponse, image=ctx.img)
    except (LLMUnavailable, AttributeError):
        return f
    if r.refuted:
        f.status, f.downgrade_reason = "NEEDS_REVIEW", f"A second-pass reviewer could plausibly refute this: {r.reason}"
    return f
