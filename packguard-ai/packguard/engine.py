"""Orchestrates extraction data -> rule checks -> grounding -> report."""
import json
from packguard.checks import REGISTRY
from packguard.config import SAMPLES
from packguard.grounding import ground
from packguard.schemas import CheckReport, overall_verdict

ORDER = {"FAIL": 0, "NEEDS_REVIEW": 1, "PASS": 2}

def load_sample(name: str):
    """Return (extraction, rules, approved_info) for 'errors' or 'clean' in Demo mode."""
    ld = lambda p: json.loads((SAMPLES / p).read_text(encoding="utf-8"))
    return ld(f"cached/extraction_{name}.json"), ld("rules.json"), ld("approved_product_info.json")

def run(x: dict, rules: list[dict], approved: dict, name: str = "artwork", mode: str = "demo") -> CheckReport:
    fs = [ground(REGISTRY[r["type"]](r, x, approved), x["blocks"]) for r in rules]
    fs.sort(key=lambda f: ORDER[f.status])
    for i, f in enumerate(fs, 1):
        f.id = i
    counts = {s: sum(f.status == s for f in fs) for s in ORDER}
    return CheckReport(artwork=name, mode=mode, findings=fs, counts=counts, verdict=overall_verdict(fs))
