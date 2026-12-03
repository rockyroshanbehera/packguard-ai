import pytest
from packguard import visual_analysis as va
from packguard.checks.context import CheckContext
from packguard.checks import deterministic as d
from packguard.schemas import ArtworkData, BBox, Rule, TextBlock
from packguard.textutil import parse_quantity, reconcile_currency, to_base_units, find_license_digits

BB = BBox(x=0.05, y=0.8, w=0.1, h=0.01)


def rule(ct, params, id="R-T", sev="major"):
    return Rule(id=id, title="t", text="t", category="typography", severity=sev, check_type=ct, params=params)


def ctx(blocks, fields=None, approved=None, colors=None, logos=None):
    art = ArtworkData(width_px=2400, height_px=1600, dpi=300, text_blocks=blocks, extracted_fields=fields or {}, colors=colors or [], logos=logos or [])
    return CheckContext(art=art, approved=approved or {"net_quantity": {"value": 200, "unit": "g"}, "mrp": {"value": 55}}, img=None)


def blk(text, role, conf=95, source="both", mm=None, bbox=BB, contrast=None, i="t1"):
    return TextBlock(id=i, text=text, bbox=bbox, role=role, ocr_confidence=conf, source=source, est_font_height_mm=mm, contrast_ratio=contrast)


def test_font_height_mm():
    assert va.est_font_height_mm(14, 300) == pytest.approx(1.185, abs=0.01)
    assert va.est_font_height_mm(23.62, 300) == pytest.approx(2.0, abs=0.01)


def test_delta_e_and_color_thresholds():
    assert va.delta_e76((228, 87, 46), (228, 87, 46)) == 0
    assert 8.5 < va.delta_e76(va.hex_to_rgb("#C94A27"), va.hex_to_rgb("#E4572E")) < 10
    from packguard.schemas import ColorSample
    r = rule("deterministic_color", {"measure": "brand_color", "role": "brand", "brand_hex": "#E4572E", "tolerance_deltaE": 6.0})
    for hexv, status in (("#E4572E", "PASS"), ("#E4572E", "PASS"), ("#D6532C", "PASS"), ("#C94A27", "FAIL")):
        c = ctx([blk("Brand", "brand")], colors=[ColorSample(element_name="brand", bbox=BB, dominant_hex=hexv)])
        assert d.check_color(r, c)[0].status == status
    c = ctx([blk("Brand", "brand")], colors=[ColorSample(element_name="brand", bbox=BB, dominant_hex="#D24E2A")])
    de = va.delta_e76(va.hex_to_rgb("#D24E2A"), va.hex_to_rgb("#E4572E"))
    assert d.check_color(r, c)[0].status == ("NEEDS_REVIEW" if 6 < de <= 8 else ("PASS" if de <= 6 else "FAIL"))


def test_contrast_ratio():
    assert va.contrast_ratio((0, 0, 0), (255, 255, 255)) == pytest.approx(21, abs=0.01)
    assert va.contrast_ratio((120, 120, 120), (120, 120, 120)) == pytest.approx(1.0)
    r = rule("deterministic_color", {"measure": "contrast", "min_ratio": 4.5})
    assert d.check_color(r, ctx([blk("Lic", "fssai_license", contrast=1.3)]))[0].status == "NEEDS_REVIEW"
    assert d.check_color(r, ctx([blk("Lic", "fssai_license", contrast=9.0)]))[0].status == "PASS"


def test_quantity_mismatch_and_units():
    r = rule("deterministic_match", {"field": "net_quantity"}, "R-QTY-02")
    c = ctx([blk("Net Qty: 250 g", "net_quantity")], fields={"net_quantity_value": 250, "net_quantity_unit": "g"})
    f = d.check_match(r, c)[0]
    assert (f.status, f.expected_value, f.observed_value) == ("FAIL", "200 g", "250 g") and f.confidence >= 0.9
    c = ctx([blk("Net Qty: 0.2 kg", "net_quantity")], fields={"net_quantity_value": 0.2, "net_quantity_unit": "kg"})
    assert d.check_match(r, c)[0].status == "PASS"  # kg normalised to g
    c = ctx([blk("Net Qty: 250 g", "net_quantity")], fields={"net_quantity_value": 200, "net_quantity_unit": "g"})
    assert d.check_match(r, c)[0].status == "NEEDS_REVIEW"  # two readers disagree -> no definite fail


def test_mrp_currency_glyph_misread_is_reconciled():
    assert reconcile_currency(755, 55) and reconcile_currency(55, 55) and not reconcile_currency(60, 55)
    r = rule("deterministic_match", {"field": "mrp"}, "R-DAT-01")
    c = ctx([blk("MRP 755 (incl. of all taxes)", "mrp")], fields={"mrp": 55})
    assert d.check_match(r, c)[0].status == "PASS"
    c = ctx([blk("MRP 60 (incl. of all taxes)", "mrp")], fields={"mrp": 60})
    assert d.check_match(r, c)[0].status == "FAIL"


def test_font_size_rule():
    r = rule("deterministic_font_size", {"roles": ["net_quantity"], "min_font_mm": 2.0})
    assert d.check_font_size(r, ctx([blk("Net Qty 200 g", "net_quantity", mm=1.2)]))[0].status == "FAIL"
    assert d.check_font_size(r, ctx([blk("Net Qty 200 g", "net_quantity", mm=2.5)]))[0].status == "PASS"
    assert d.check_font_size(r, ctx([blk("Net Qty 200 g", "net_quantity", mm=1.95)]))[0].status == "NEEDS_REVIEW"  # within measurement error


def test_absence_requires_both_readers():
    r = rule("deterministic_presence", {"kind": "allergen"}, "R-ALG-01")
    ing = blk("Peanuts (68%), Salt", "ingredients")
    assert d.check_presence(r, ctx([ing], fields={"ingredients_text": "Peanuts (68%), Salt"}))[0].status == "FAIL"
    f = d.check_presence(r, ctx([ing], fields={"ingredients_text": "Peanuts", "allergen_statement": "Contains: Peanuts"}))[0]
    assert f.status == "NEEDS_REVIEW"  # vision model says present, OCR says absent
    ok = d.check_presence(r, ctx([ing, blk("Contains: Peanuts", "allergen", i="t2")], fields={"ingredients_text": "Peanuts", "allergen_statement": "Contains: Peanuts"}))[0]
    assert ok.status == "PASS"


def test_license_unreadable_is_review_not_fail():
    r = rule("deterministic_logo", {"logo": "fssai_license", "digits": 14})
    c = ctx([blk("Lic. No. 12345678901234", "fssai_license", conf=0.0, source="llm", contrast=1.3)], approved={"fssai_license": "12345678901234"})
    assert d.check_logo(r, c)[0].status == "NEEDS_REVIEW"
    c = ctx([blk("Lic. No. 12345678901234", "fssai_license", conf=95, contrast=12)], approved={"fssai_license": "12345678901234"})
    assert d.check_logo(r, c)[0].status == "PASS"
    c = ctx([blk("Lic. No. 99999999999999", "fssai_license", conf=95, contrast=12)], approved={"fssai_license": "12345678901234"})
    assert d.check_logo(r, c)[0].status == "FAIL"


def test_text_parsers():
    assert parse_quantity("Net Qty: 250 g") == (250.0, "g")
    assert to_base_units(0.5, "l") == (500.0, "ml")
    assert find_license_digits("Lic. No. 1234 5678 9012 34") == "12345678901234"
    assert find_license_digits("No. 12345") is None


def test_consistency_pass_detects_internal_mismatch():
    c = ctx([blk("Net Qty: 200 g", "net_quantity", i="t1"), blk("Net Wt. 250 g", "net_quantity", i="t2")])
    fs = d.consistency_findings(c)
    assert fs and fs[0].status == "FAIL" and "200 g" in fs[0].observed_value and "250 g" in fs[0].observed_value
