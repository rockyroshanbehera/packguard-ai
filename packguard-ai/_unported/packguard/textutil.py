"""Small deterministic text parsers (quantities, money, licence numbers)."""
from __future__ import annotations

import re

_QTY = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|g|ml|l|oz|fl\.?\s*oz|lb)\b", re.I)
_UNIT_TO_BASE = {"g": ("g", 1.0), "kg": ("g", 1000.0), "ml": ("ml", 1.0), "l": ("ml", 1000.0)}


def parse_quantity(text: str) -> tuple[float, str] | None:
    """Find the first '<number> <unit>' in text. Returns (value, unit-lowercase) or None."""
    m = _QTY.search(text.replace("\u00a0", " "))
    if not m:
        return None
    return float(m.group(1).replace(",", ".")), re.sub(r"[\s.]", "", m.group(2).lower())


def to_base_units(value: float, unit: str) -> tuple[float, str]:
    """Normalise kg->g and L->ml so 0.2 kg == 200 g."""
    base, mult = _UNIT_TO_BASE.get(unit.lower(), (unit.lower(), 1.0))
    return round(value * mult, 6), base


def fmt_qty(value: float, unit: str) -> str:
    return f"{int(value) if float(value).is_integer() else value} {unit}"


def parse_money(text: str) -> float | None:
    """Number following 'MRP' (currency glyphs are skipped)."""
    m = re.search(r"MRP\W{0,3}\s*[^\d\s]?\s*(\d+(?:\.\d+)?)", text, re.I)
    return float(m.group(1)) if m else None


def reconcile_currency(ocr_val: float | None, ref_val: float | None) -> bool:
    """True if OCR and a second reader agree, allowing for OCR reading the rupee glyph as a leading 2/7/%.

    Tesseract frequently reads the rupee sign as '2' or '7', so 'Rs 55' can come back as '755'.
    """
    if ocr_val is None or ref_val is None:
        return False
    if ocr_val == ref_val:
        return True
    a, b = f"{ocr_val:g}", f"{ref_val:g}"
    return len(a) == len(b) + 1 and a.endswith(b) and a[0] in "27"


def find_license_digits(text: str) -> str | None:
    """Return a 14-digit licence number if one is visible in text (spaces tolerated)."""
    m = re.search(r"(?<!\d)(\d[\d\s]{12,20}\d)(?!\d)", text)
    if not m:
        return None
    digits = re.sub(r"\D", "", m.group(1))
    return digits if len(digits) == 14 else None


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w%]+", " ", s.lower())).strip()
