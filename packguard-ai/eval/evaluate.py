"""Recall on planted errors, false alarms on the clean pack, and uncertainty routing."""
import json, sys
sys.path.insert(0, ".")
from packguard.config import SAMPLES
from packguard.engine import load_sample, run
truth = json.loads((SAMPLES / "ground_truth.json").read_text())
st = {f.rule_id: f.status for f in run(*load_sample("errors")).findings}
hit = sum(st[k] == v for k, v in truth.items())
fails = [k for k, v in truth.items() if v == "FAIL"]; revs = [k for k, v in truth.items() if v == "NEEDS_REVIEW"]
clean = run(*load_sample("clean")); fa = [f.rule_id for f in clean.findings if f.status == "FAIL"]
out = {"planted_detected": f"{sum(st[k]=='FAIL' for k in fails)}/{len(fails)}",
       "uncertain_routed_to_review": f"{sum(st[k]=='NEEDS_REVIEW' for k in revs)}/{len(revs)}",
       "exact_status_match": f"{hit}/{len(truth)}", "clean_false_fails": len(fa), "clean_verdict": clean.verdict}
print(json.dumps(out, indent=2)); (SAMPLES / "evaluation.json").write_text(json.dumps(out, indent=2))
