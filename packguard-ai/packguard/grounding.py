"""Evidence verification and FAIL -> NEEDS_REVIEW downgrade logic."""
from rapidfuzz import fuzz
from packguard.config import FUZZY_THRESHOLD, MIN_FAIL_CONFIDENCE, MIN_OCR_CONFIDENCE
from packguard.schemas import Finding

def _down(f: Finding, why: str) -> Finding:
    f.status, f.downgrade_reason = "NEEDS_REVIEW", why
    return f

def ground(f: Finding, blocks: list[dict]) -> Finding:
    """Attach the OCR bbox of the quoted evidence; downgrade unverifiable or low-confidence FAILs."""
    verified = f.bbox is not None
    if f.evidence and blocks:
        best = max(blocks, key=lambda b: fuzz.partial_ratio(f.evidence.lower(), b["text"].lower()))
        if fuzz.partial_ratio(f.evidence.lower(), best["text"].lower()) >= FUZZY_THRESHOLD:
            f.bbox, f.evidence_ocr_conf, verified = best["bbox"], best["ocr_conf"], True
    if f.status != "FAIL":
        return f
    if not f.absence and not verified:
        return _down(f, "Evidence could not be verified against OCR text.")
    if f.confidence < MIN_FAIL_CONFIDENCE:
        return _down(f, f"Confidence {f.confidence:.2f} is below {MIN_FAIL_CONFIDENCE}.")
    if f.evidence_ocr_conf is not None and f.evidence_ocr_conf < MIN_OCR_CONFIDENCE:
        return _down(f, "OCR confidence for the evidence is low.")
    return f
