"""Follow-up Q&A grounded in the finding and its rule (rule-based in this build)."""
def answer(f, rule: dict, q: str) -> str:
    q = q.lower()
    if "fix" in q or "how" in q:
        return (f.suggested_fix or "Nothing to fix.") + f" ({f.rule_id})"
    if "rule" in q:
        return f"{f.rule_id}: {rule['title']} (severity {rule['severity']})."
    if "why" in q:
        return f"{f.summary} {f.downgrade_reason or ''} Rule {f.rule_id}.".strip()
    return f"I'm not sure. The finding rests on '{f.evidence}' under {f.rule_id}; escalate it for a human decision."
