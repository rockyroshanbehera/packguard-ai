from packguard import config
from packguard.rulebook import RuleIndex, load_curated, parse_rule_statements, read_rulebook_text, rules_for_regime, rules_from_text

MD = (config.SAMPLES_DIR / "rulebook.md").read_text(encoding="utf-8")


def test_sample_rulebook_parses_all_rules():
    parsed = parse_rule_statements(MD)
    ids = [p["id"] for p in parsed]
    assert len(ids) == 17 and len(set(ids)) == 17
    assert {"R-QTY-01", "R-QTY-02", "R-TYP-01", "R-ALG-01", "R-COL-01", "R-MKT-01", "R-LEG-01"} <= set(ids)
    assert next(p for p in parsed if p["id"] == "R-TYP-01")["severity"] == "major"


def test_every_parsed_rule_has_curated_structure():
    rules = rules_from_text(MD, load_curated())
    assert {r.id for r in rules} == {p["id"] for p in parse_rule_statements(MD)}
    assert all(r.check_type != "llm_judgment" or r.id in ("R-MKT-01", "R-MKT-02") for r in rules)
    assert next(r for r in rules if r.id == "R-COL-01").params["tolerance_deltaE"] == 6.0


def test_pdf_rulebook_parses_same_ids():
    data = (config.SAMPLES_DIR / "rulebook.pdf").read_bytes()
    ids = {p["id"] for p in parse_rule_statements(read_rulebook_text(data, "rulebook.pdf"))}
    assert ids == {p["id"] for p in parse_rule_statements(MD)}


def test_unknown_rule_falls_back_to_llm_judgment_without_llm():
    txt = "- **R-NEW-01 · Recycling mark** — A recycling mark must be present. *(minor)*"
    r = rules_from_text(txt, load_curated())[0]
    assert r.id == "R-NEW-01" and r.check_type == "llm_judgment" and r.severity == "minor"


def test_regime_rule_sets():
    allr = load_curated()
    assert len(rules_for_regime(allr, "US")) == 4 and len(rules_for_regime(allr, "IN")) == 17


def test_rule_retrieval_finds_relevant_rule():
    idx = RuleIndex(rules_for_regime(load_curated(), "IN"), use_embeddings=False)
    assert idx.search("peanut allergen statement missing", 1)[0][0] == "R-ALG-01"
    assert idx.search("brand colour delta E", 1)[0][0] == "R-COL-01"
