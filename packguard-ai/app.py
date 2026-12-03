"""PackGuard AI - Streamlit UI (Demo mode with cached extraction)."""
import json
import streamlit as st
from packguard.annotate import render
from packguard.chat import answer
from packguard.engine import load_sample, run

st.set_page_config(page_title="PackGuard AI", layout="wide")
st.title("PackGuard AI: Is this packaging artwork ready to launch?")
st.caption("Artwork + rulebook + approved product info -> evidence-backed PASS / FAIL / NEEDS REVIEW findings.")
with st.sidebar:
    mode = st.radio("Mode", ["Demo mode (offline, cached)", "Live AI mode"])
    st.selectbox("Regime", ["India - FSSAI", "US - FDA (stub)"])
    st.markdown("[FSSAI labelling regulations](https://www.fssai.gov.in/upload/uploadfiles/files/Packaging_Labelling_Regulations.pdf)  \n"
                "[FDA food labeling guide](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/guidance-industry-food-labeling-guide)")
if mode.startswith("Live"):
    st.warning("Live adapter is not part of this build; using cached Demo data.")
name = st.radio("Step 1 - Artwork", ["errors", "clean"], horizontal=True, format_func=lambda n: f"artwork_{'with_errors' if n == 'errors' else 'clean'} (sample)")
x, rules, approved = load_sample(name)
st.subheader("Step 2 - Parsed rules (editable)")
rules = st.data_editor(rules, column_order=["id", "title", "severity", "type"], use_container_width=True, key=f"r{name}")
if st.button("Run compliance check", type="primary") or st.session_state.get("ran") == name:
    st.session_state["ran"] = name
    rep = run(x, [dict(r) for r in rules], approved, f"artwork_{name}")
    c = rep.counts
    {"READY": st.success, "NOT_READY": st.error, "REVIEW_REQUIRED": st.warning}[rep.verdict](
        f"**{rep.verdict.replace('_', ' ')}**   ❌ {c['FAIL']} Fail   ⚠️ {c['NEEDS_REVIEW']} Review   ✅ {c['PASS']} Pass")
    left, right = st.columns([1.1, 1])
    show = left.multiselect("Show", ["FAIL", "NEEDS_REVIEW", "PASS"], ["FAIL", "NEEDS_REVIEW", "PASS"])
    left.image(render(x, rep.findings, show))
    with left.expander("What the AI saw"):
        st.json({"fields": x["fields"], "logos": x["logos"], "colors": x["colors"], "ocr_blocks": [{k: b[k] for k in ("text", "role", "ocr_conf")} for b in x["blocks"]]})
    by_rule = {r["id"]: r for r in rules}
    for f in rep.findings:
        if f.status not in show: continue
        icon = {"FAIL": "❌", "NEEDS_REVIEW": "⚠️", "PASS": "✅"}[f.status]
        with right.expander(f"{icon} #{f.id} {f.rule_id} - {f.summary}", expanded=f.status == "FAIL"):
            st.write(f"**Expected:** {f.expected}  |  **Observed:** {f.observed}")
            st.caption(f"Evidence: “{f.evidence}” · confidence {f.confidence:.0%} · checked by {f.checked_by}")
            st.progress(f.confidence)
            if f.downgrade_reason: st.info(f"Why not a definite fail? {f.downgrade_reason}")
            if f.suggested_fix: st.write(f"**Suggested fix:** {f.suggested_fix}")
            d = st.radio("Reviewer", ["-", "Accept", "Dismiss", "Escalate"], horizontal=True, key=f"d{f.id}{name}")
            f.reviewer_decision = None if d == "-" else d
            q = st.text_input("Ask about this finding (e.g. Why? How do I fix this?)", key=f"q{f.id}{name}")
            if q: st.write(answer(f, by_rule[f.rule_id], q))
    right.download_button("Download JSON report", json.dumps(rep.model_dump(), indent=2, ensure_ascii=False), "packguard_report.json")
