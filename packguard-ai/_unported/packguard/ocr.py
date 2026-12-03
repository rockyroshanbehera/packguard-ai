"""Tesseract OCR with line-level boxes (normalised 0-1)."""
from __future__ import annotations

import re
import statistics
from collections import defaultdict

from PIL import Image

from . import config
from .schemas import BBox, TextBlock


class OCRUnavailable(RuntimeError):
    """Raised when Tesseract is not installed."""


def tesseract_available() -> bool:
    try:
        import pytesseract
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def run_ocr(img: Image.Image, scale: int = config.OCR_SCALE) -> list[TextBlock]:
    """OCR the image. Words are grouped into lines; lines are split where a wide gap separates
    two items (e.g. a logo next to a licence number). Boxes are normalised to 0-1."""
    if not tesseract_available():
        raise OCRUnavailable("Tesseract is not installed")
    import pytesseract
    big = img.resize((img.width * scale, img.height * scale), Image.LANCZOS) if scale > 1 else img
    d = pytesseract.image_to_data(big, lang=config.OCR_LANG, config="--psm 11",
                                  output_type=pytesseract.Output.DICT)
    lines: dict[tuple, list[dict]] = defaultdict(list)
    for i, txt in enumerate(d["text"]):
        if not txt.strip():
            continue
        lines[(d["block_num"][i], d["par_num"][i], d["line_num"][i])].append(
            dict(t=txt.strip(), l=d["left"][i] / scale, tp=d["top"][i] / scale,
                 w=d["width"][i] / scale, h=d["height"][i] / scale, c=max(float(d["conf"][i]), 0.0)))
    blocks: list[TextBlock] = []
    for words in lines.values():
        words.sort(key=lambda w: w["l"])
        med_h = statistics.median(w["h"] for w in words)
        segs, cur = [], [words[0]]
        for w in words[1:]:
            gap = w["l"] - (cur[-1]["l"] + cur[-1]["w"])
            if gap > 0.8 * med_h:
                segs.append(cur); cur = [w]
            else:
                cur.append(w)
        segs.append(cur)
        for seg in segs:
            text = " ".join(w["t"] for w in seg)
            if not re.search(r"[A-Za-z0-9]", text):
                continue
            l = min(w["l"] for w in seg); t = min(w["tp"] for w in seg)
            r = max(w["l"] + w["w"] for w in seg); b = max(w["tp"] + w["h"] for w in seg)
            blocks.append(TextBlock(
                id=f"t{len(blocks) + 1}", text=text,
                bbox=BBox(x=l / img.width, y=t / img.height, w=(r - l) / img.width, h=(b - t) / img.height),
                ocr_confidence=round(sum(w["c"] for w in seg) / len(seg), 1), source="ocr"))
    blocks.sort(key=lambda b: (b.bbox.y, b.bbox.x))
    for i, b in enumerate(blocks, 1):
        b.id = f"t{i}"
    return blocks
