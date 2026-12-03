"""Thresholds and paths (all tunable values live here)."""
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
MIN_FAIL_CONFIDENCE = 0.80
MIN_OCR_CONFIDENCE = 60
FUZZY_THRESHOLD = 85
MIN_CONTRAST = 4.5
DPI = 300
