"""JSON + self-contained HTML export."""
from __future__ import annotations

import base64
import html
import io

from PIL import Image

from .schemas import CheckReport, Finding, compute_verdict

ORDER = {"FAIL": 0, "NEEDS_REVIEW": 1, "PASS": 2}
LABEL = {"READY": "READY", "NOT_READY": "NOT READY", "REVIEW_REQUIRED": "REVIEW REQUIRED"}
COL = {"FAIL": "#d92d20", "NEEDS_REVIEW": "#d97706", "PASS": "#16a34a"}


def count(findings: list[Finding]) -> dict[str, int]:
    return {s: sum(f.status == s for f in findings) for s in ("FAIL", "NEEDS_REVIEW", "PASS")}


def apply_decisions(report: CheckReport, decisions: dict[int, str]) -> CheckReport:
    """Return a copy of the report with the reviewer's Accept/Dismiss/Escalate decisions attached."""
    rep = report.model_copy(deep=True)
    for f in rep.findings:
        f.reviewer_decision = decisions.get(f.id)
    done = sum(1 for f in rep.findings if f.reviewer_decision)
    rep.run_metadata["reviewer_decisions"] = {"decided": done, "total": len(rep.findings),
                                             "escalated": sum(f.reviewer_decision == "Escalate" for f in rep.findings),
                                             "dismissed": sum(f.reviewer_decision == "Dismiss" for f in rep.findings)}
    return rep


def to_json(report: CheckReport) -> str:
    return report.model_dump_json(indent=2)


def to_html(report: CheckReport, annotated: Image.Image | None = None) -> str:
    """Self-contained HTML (annotated image embedded as base64)."""
    esc = html.escape
    img_tag = ""
    if annotated is not None:
        im = annotated.copy(); im.thumbnail((1600, 1600))
        buf = io.BytesIO(); im.save(buf, "PNG")
        img_tag = f'<img alt="annotated artwork" src="data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}" style="max-width:100%;border:1px solid #ddd">'
    c = report.summary_counts
    cards = []
    for f in sorted(report.findings, key=lambda x: (ORDER[x.status], x.id)):
        dg = f'<p class="why"><b>Why not a definite fail?</b> {esc(f.downgrade_reason)}</p>' if f.downgrade_reason else ""
        dec = f'<p><b>Reviewer:</b> {esc(f.reviewer_decision)}</p>' if f.reviewer_decision else ""
        cards.append(f'''<div class="card" style="border-left:6px solid {COL[f.status]}"><h3>#{f.id} <span style="color:{COL[f.status]}">{f.status.replace("_", " ")}</span> · {esc(f.rule_id)} {esc(f.rule_title)}</h3>
<p><b>{esc(f.summary)}</b></p><p>Expected: <code>{esc(f.expected_value)}</code> · Observed: <code>{esc(f.observed_value)}</code> · Confidence {f.confidence:.0%} · checked by {f.checked_by}</p>
<p>Evidence: “{esc(f.evidence_text)}”</p><p>{esc(f.explanation)}</p><p>Suggested fix: {esc(f.suggested_fix)}</p>{dg}{dec}<p class="rule">Rule: {esc(f.rule_text)}</p></div>''')
    v = report.overall_verdict
    vc = {"READY": "#16a34a", "NOT_READY": "#d92d20", "REVIEW_REQUIRED": "#d97706"}[v]
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><title>PackGuard AI report</title>
<style>body{{font:15px system-ui,sans-serif;max-width:1000px;margin:24px auto;padding:0 16px;color:#1b1f24}}.card{{border:1px solid #ddd;border-radius:8px;padding:4px 14px;margin:12px 0}}
.banner{{background:{vc};color:#fff;padding:14px 18px;border-radius:10px;font-size:20px;font-weight:700}}.why{{background:#fff4e0;padding:6px 8px;border-radius:6px}}.rule{{color:#667;font-size:13px}}</style>
<h1>PackGuard AI report: {esc(report.artwork_name)}</h1><div class="banner">{LABEL[v]} &nbsp; ❌ {c["FAIL"]} fail · ⚠️ {c["NEEDS_REVIEW"]} needs review · ✅ {c["PASS"]} pass</div>
<p>Generated {esc(report.created_at)} · mode {esc(str(report.run_metadata.get("mode")))}</p>{img_tag}{"".join(cards)}</html>'''
