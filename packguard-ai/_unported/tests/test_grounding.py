from packguard import config
from packguard.grounding import ground_finding, match_evidence
from packguard.schemas import BBox, Finding, TextBlock, compute_verdict

TH = config.Thresholds()
BB = BBox(x=0.1, y=0.1, w=0.2, h=0.05)
BLOCKS = [TextBlock(id="t1", text="100% Natural & Healthiest Snack", bbox=BB, ocr_confidence=95, source="both"),
          TextBlock(id="t2", text="Blurry", bbox=BB, ocr_confidence=30, source="ocr")]


def fnd(**kw):
    base = dict(rule_id="R-X", rule_title="t", rule_text="t", status="FAIL", severity="major", confidence=0.9, summary="s", explanation="e", checked_by="llm")
    base.update(kw)
    return Finding(**base)


def test_verified_quote_attaches_bbox_and_stays_fail():
    f = ground_finding(fnd(evidence_text="100% natural and healthiest snack"), BLOCKS, TH)
    assert f.status == "FAIL" and f.evidence_bbox == BB and f.evidence_block_id == "t1"


def test_unverifiable_quote_is_downgraded():
    f = ground_finding(fnd(evidence_text="Clinically proven to cure everything"), BLOCKS, TH)
    assert f.status == "NEEDS_REVIEW" and "could not be verified" in f.downgrade_reason


def test_low_confidence_is_downgraded():
    f = ground_finding(fnd(evidence_text="Healthiest Snack", confidence=0.7), BLOCKS, TH)
    assert f.status == "NEEDS_REVIEW" and "0.70" in f.downgrade_reason


def test_low_ocr_confidence_downgrades_unless_corroborated():
    f = ground_finding(fnd(checked_by="code", evidence_block_id="t2"), BLOCKS, TH)
    assert f.status == "NEEDS_REVIEW" and "OCR confidence" in f.downgrade_reason
    g = ground_finding(fnd(checked_by="code", evidence_block_id="t2", corroborated=True), BLOCKS, TH)
    assert g.status == "FAIL"


def test_absence_fail_is_not_downgraded_for_missing_quote():
    f = ground_finding(fnd(is_absence=True, checked_by="code+llm", evidence_text="Contains: Peanuts"), BLOCKS, TH)
    assert f.status == "FAIL"


def test_unverifiable_pass_is_not_trusted():
    f = ground_finding(fnd(status="PASS", evidence_text="Totally invented sentence"), BLOCKS, TH)
    assert f.status == "NEEDS_REVIEW"


def test_threshold_is_configurable():
    f = ground_finding(fnd(evidence_text="Healthiest Snack", confidence=0.7), BLOCKS, config.Thresholds(fail_min_confidence=0.6))
    assert f.status == "FAIL"


def test_match_evidence_threshold():
    assert match_evidence("Healthiest Snack", BLOCKS)[0].id == "t1"
    assert match_evidence("nothing alike here", BLOCKS)[0] is None


def test_overall_verdict_logic():
    F = lambda s, sev="major": fnd(status=s, severity=sev)
    assert compute_verdict([F("FAIL", "critical"), F("PASS")]) == "NOT_READY"
    assert compute_verdict([F("FAIL", "major")]) == "NOT_READY"
    assert compute_verdict([F("NEEDS_REVIEW"), F("PASS")]) == "REVIEW_REQUIRED"
    assert compute_verdict([F("PASS")]) == "READY"
    assert compute_verdict([]) == "READY"
