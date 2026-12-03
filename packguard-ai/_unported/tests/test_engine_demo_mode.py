"""End-to-end Demo-mode run on the samples (no API key, no network)."""
import json

import pytest

from packguard import annotate, chat, config, report as rpt
from packguard.engine import run_check
from packguard.llm_client import LLMClient, LLMUnavailable
from packguard.schemas import ArtworkData, ExtractionResponse

S = config.SAMPLES_DIR
pytestmark = pytest.mark.skipif(not (S / "artwork_with_errors.png").exists(), reason="run `make generate-samples` first")


@pytest.fixture(scope="module")
def run_err(rules, approved, demo_llm):
    return run_check(S / "artwork_with_errors.png", rules, approved, demo_llm, artwork_name="e", filename="artwork_with_errors.png")


@pytest.fixture(scope="module")
def run_clean(rules, approved, demo_llm):
    return run_check(S / "artwork_clean.png", rules, approved, demo_llm, artwork_name="c", filename="artwork_clean.png")


def status(rep, rule_id):
    return next(f for f in rep.findings if f.rule_id == rule_id)


def test_planted_errors_get_expected_statuses(run_err):
    rep, _ = run_err
    gt = json.loads((S / "ground_truth.json").read_text(encoding="utf-8"))
    for e in gt["planted_errors"]:
        assert status(rep, e["rule_id"]).status == e["expected_status"], e["description"]
    assert rep.overall_verdict == "NOT_READY"


def test_correct_items_pass_without_false_alarms(run_err):
    rep, _ = run_err
    for rid in json.loads((S / "ground_truth.json").read_text(encoding="utf-8"))["must_pass"]:
        assert status(rep, rid).status == "PASS", rid


def test_every_finding_cites_rule_and_evidence_box(run_err):
    rep, _ = run_err
    for f in rep.findings:
        assert f.rule_id and f.rule_text
        if f.status != "PASS" or f.rule_id != "R-LOG-01":
            assert f.evidence_bbox is not None, f.rule_id
    assert status(rep, "R-MKT-01").evidence_text.startswith("100%")


def test_values_are_exact(run_err):
    rep, _ = run_err
    q = status(rep, "R-QTY-02")
    assert (q.expected_value, q.observed_value) == ("200 g", "250 g")
    assert 1.0 < float(status(rep, "R-TYP-01").observed_value.split()[1]) < 1.5
    assert "ΔE 9" in status(rep, "R-COL-01").observed_value


def test_uncertain_licence_is_review_with_reason(run_err):
    f = status(run_err[0], "R-LOG-03")
    assert f.status == "NEEDS_REVIEW" and "cannot" in f.explanation.lower() or "unreadable" in f.observed_value.lower()


def test_clean_artwork_is_ready(run_clean):
    rep, _ = run_clean
    assert rep.overall_verdict == "READY" and rep.summary_counts["FAIL"] == 0 and rep.summary_counts["NEEDS_REVIEW"] <= 1


def test_demo_mode_makes_no_live_calls(run_err):
    assert run_err[0].run_metadata["llm_live_calls"] == 0


def test_cache_miss_degrades_to_review_not_crash(rules, approved):
    import numpy  # noqa
    from PIL import Image
    blank = S.parent / "tests" / "_blank.png"
    Image.new("RGB", (800, 600), "white").save(blank)
    try:
        rep, _ = run_check(blank, rules, approved, LLMClient(None), artwork_name="blank", filename="blank.png")
    finally:
        blank.unlink()
    assert rep.overall_verdict != "READY" and rep.run_metadata["llm_cache_misses"] >= 1


def test_llm_invalid_json_retries_once_then_fails(tmp_path):
    calls = []

    class Bad:
        provenance = "test"

        def complete(self, system, prompt, image_b64):
            calls.append(1)
            return "not json"
    with pytest.raises(LLMUnavailable):
        LLMClient(Bad(), cache_dir=tmp_path).call_json("extract", "k", "p", ExtractionResponse)
    assert len(calls) == 2


def test_llm_caches_response(tmp_path):
    class Good:
        provenance = "test"

        def complete(self, system, prompt, image_b64):
            return '```json\n{"fields": {"product_name": "X"}}\n```'
    c = LLMClient(Good(), cache_dir=tmp_path)
    assert c.call_json("extract", "k", "p", ExtractionResponse).fields["product_name"] == "X"
    assert LLMClient(None, cache_dir=tmp_path).call_json("extract", "k", "p", ExtractionResponse).fields["product_name"] == "X"


def test_report_export_chat_and_annotation(run_err):
    rep, img = run_err
    rep2 = rpt.apply_decisions(rep, {1: "Escalate"})
    assert json.loads(rpt.to_json(rep2))["findings"][0]["reviewer_decision"] == "Escalate"
    html = rpt.to_html(rep2, annotate.annotate(img, rep2.findings))
    assert "data:image/png;base64" in html and "NOT READY" in html and "R-QTY-02" in html
    f = status(rep, "R-QTY-02")
    ans = chat.answer(f, "What would fix it?", ArtworkData(), {}, None, None)
    assert "R-QTY-02" in ans.answer and "200 g" in ans.answer
    assert "not sure" in chat.answer(f, "what is the weather", ArtworkData(), {}, None, None).answer.lower()
    crop = annotate.crop_evidence(img, f.evidence_bbox)
    assert crop.width >= 300
