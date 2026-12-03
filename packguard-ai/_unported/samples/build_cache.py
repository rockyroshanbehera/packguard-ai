"""Pre-populate samples/cached/ so Demo mode works offline.

  python -m samples.build_cache          # SYNTHETIC cache (no API key): answers derived from the generator's ground truth
  python -m samples.build_cache --live   # REAL cache: calls the Anthropic model (needs ANTHROPIC_API_KEY)

Honesty note: the default cache is produced by a rule-based stand-in for the LLM (HeuristicBackend) that sees the
generator's layout file. It exercises exactly the same cache/validation path as a live model, but it is NOT
real model output. Run with --live once you have an API key to replace it.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from packguard import config
from packguard.engine import run_check
from packguard.llm_client import AnthropicBackend, LLMClient
from packguard.rulebook import load_curated, rules_for_regime

S = config.SAMPLES_DIR
W, H = 2400, 1600
BANNED = [r"100% natural", r"healthiest", r"\bbest\b", r"\bcures?\b", r"\bpure\b"]
NUTRIENT = r"source of|rich in|high in|low in|free from"


class HeuristicBackend:
    """Rule-based stand-in for the LLM, driven by the generator's layout file."""
    provenance = "synthetic-demo"

    def __init__(self):
        self.layout: dict = {}

    def _bb(self, b):
        l, t, r, bt = b
        return {"x": l / W, "y": t / H, "w": (r - l) / W, "h": (bt - t) / H}

    def complete(self, system, prompt, image_b64):
        if prompt.startswith("Read the packaging artwork"):
            return json.dumps(self._extract())
        if prompt.startswith("Judge ONE"):
            return json.dumps(self._judge(prompt))
        if prompt.startswith("You are a skeptical"):
            return json.dumps({"refuted": False, "reason": "No substantiation appears in approved_claims, so the claim stands."})
        raise ValueError("unsupported synthetic task")

    def _extract(self):
        els = self.layout["elements"]
        by = lambda role: next((e for e in els if e["role"] == role), None)
        qty = by("net_quantity")["text"]
        m = re.search(r"(\d+)\s*(g|kg|ml|l)", qty)
        mrp = re.search(r"(\d+)", by("mrp")["text"].replace("MRP", ""))
        lic = by("fssai_license")["text"]
        alg = by("allergen")
        return {
            "fields": {"product_name": by("product_name")["text"], "brand_name": by("brand")["text"],
                       "net_quantity_value": float(m.group(1)), "net_quantity_unit": m.group(2), "mrp": float(mrp.group(1)),
                       "mrp_currency": "INR", "ingredients_text": by("ingredients")["text"],
                       "allergen_statement": alg["text"] if alg else None,
                       "fssai_number": re.sub(r"\D", "", lic) if not by("fssai_license")["uncertain"] else re.sub(r"\D", "", lic),
                       "manufacturer_address": by("address")["text"], "best_before_text": by("best_before")["text"], "country_of_sale_guess": "IN"},
            "text_blocks": [{"text": e["text"], "role": e["role"], "bbox": self._bb(e["bbox_px"])} for e in els],
            "logos": [{"name": l["name"], "present": True, "confidence": 0.93, "bbox": self._bb(l["bbox_px"])} for l in self.layout["logos"]]
                     + [{"name": "recycle_mark", "present": False, "confidence": 0.8, "bbox": None}],
            "claims": self.layout["claims"], "uncertain_text": self.layout["uncertain"]}

    def _judge(self, prompt):
        rid = re.search(r"RULE (\S+):", prompt).group(1)
        claims = json.loads(re.search(r"EXTRACTED_CLAIMS: (\[.*\])", prompt).group(1))
        if rid == "R-MKT-01":
            hit = next((c for c in claims if any(re.search(p, c, re.I) for p in BANNED)), None)
            if hit:
                return {"status": "FAIL", "confidence": 0.91, "evidence_quote": hit,
                        "explanation": f"The pack claims “{hit}”, absolute wording that the rulebook only allows with documented substantiation. The approved product info lists no approved claims, so none is documented.",
                        "suggested_fix": "Remove the claim or attach documented substantiation to the approved product info."}
            return {"status": "PASS", "confidence": 0.9, "evidence_quote": "", "explanation": "No absolute or unsubstantiated claims were found on the pack.", "suggested_fix": "None"}
        if rid == "R-MKT-02":
            hit = next((c for c in claims if re.search(NUTRIENT, c, re.I)), None)
            if hit:
                return {"status": "NEEDS_REVIEW", "confidence": 0.6, "evidence_quote": hit,
                        "explanation": "A nutrient claim is made. A nutrition table is present, but whether it supports this wording depends on regulatory thresholds the demo rulebook does not define, so a person should decide.",
                        "suggested_fix": "Confirm the nutrition table supports the claim, or remove it."}
            return {"status": "PASS", "confidence": 0.9, "evidence_quote": "", "explanation": "No nutrient or health claims were found.", "suggested_fix": "None"}
        return {"status": "NEEDS_REVIEW", "confidence": 0.3, "evidence_quote": "", "explanation": "No synthetic rule for this id.", "suggested_fix": ""}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="use the real Anthropic model")
    args = ap.parse_args()
    backend = AnthropicBackend() if args.live else HeuristicBackend()
    for f in config.CACHE_DIR.glob("*.json"):
        f.unlink()
    rules = rules_for_regime(load_curated(), "IN")
    approved = json.loads((S / "approved_product_info.json").read_text(encoding="utf-8"))
    for name in ("artwork_with_errors", "artwork_clean"):
        if isinstance(backend, HeuristicBackend):
            backend.layout = json.loads((S / f"{name}.layout.json").read_text(encoding="utf-8"))
        llm = LLMClient(backend, write_cache=True)
        rep, _ = run_check(S / f"{name}.png", rules, approved, llm, artwork_name=f"{name}.png", filename=f"{name}.png", mode="cache-build")
        print(f"{name}: {rep.overall_verdict} {rep.summary_counts}  (llm calls: {llm.stats['calls']})")
    print("Cache written to", config.CACHE_DIR, "| provenance:", backend.provenance)


if __name__ == "__main__":
    sys.exit(main())
