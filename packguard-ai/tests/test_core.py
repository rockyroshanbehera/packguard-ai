import pytest
from packguard.checks import contrast, delta_e, font_mm
from packguard.engine import load_sample, run
from packguard.grounding import ground
from packguard.schemas import Finding, overall_verdict

def mkf(status, sev="major", **k):
    return Finding(rule_id="R", title="t", severity=sev, status=status, confidence=k.pop("confidence", .9), summary="s", **k)

def test_font_mm(): assert font_mm(23.62, 300) == pytest.approx(2.0, abs=.01)
def test_delta_e(): assert delta_e("#E4572E", "#E4572E") == 0 and delta_e("#C94A27", "#E4572E") > 6
def test_contrast(): assert contrast("#000000", "#ffffff") == pytest.approx(21, abs=.1)
def test_verdict():
    assert overall_verdict([mkf("FAIL")]) == "NOT_READY"
    assert overall_verdict([mkf("FAIL", "minor")]) == "REVIEW_REQUIRED"
    assert overall_verdict([mkf("PASS")]) == "READY"
def test_unverified_evidence_downgraded():
    f = ground(mkf("FAIL", evidence="totally absent phrase"), [{"text": "Net Qty: 250 g", "bbox": [0, 0, 1, 1], "ocr_conf": 90}])
    assert f.status == "NEEDS_REVIEW" and f.downgrade_reason
def test_low_confidence_downgraded():
    f = ground(mkf("FAIL", confidence=.5, evidence="Net Qty"), [{"text": "Net Qty: 250 g", "bbox": [0, 0, 1, 1], "ocr_conf": 90}])
    assert f.status == "NEEDS_REVIEW"
def test_demo_errors():
    st = {f.rule_id: f.status for f in run(*load_sample("errors")).findings}
    for k in ["R-QTY-02", "R-ALG-01", "R-TYP-01", "R-COL-01", "R-MKT-01", "R-DAT-01"]: assert st[k] == "FAIL", k
    assert st["R-LEG-01"] == st["R-MKT-02"] == "NEEDS_REVIEW"
    for k in ["R-LOG-01", "R-LOG-02", "R-DAT-02", "R-MFR-01", "R-DTE-01"]: assert st[k] == "PASS", k
def test_demo_clean():
    r = run(*load_sample("clean")); assert r.counts["FAIL"] == 0 and r.counts["NEEDS_REVIEW"] <= 1
