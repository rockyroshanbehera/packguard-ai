"""Vision-LLM structured extraction merged with OCR. Boxes always come from OCR when available."""
from __future__ import annotations

from typing import Optional

from PIL import Image
from rapidfuzz import fuzz

from . import config
from .llm_client import LLMClient, LLMUnavailable
from .prompts import EXTRACT
from .schemas import ArtworkData, BBox, ExtractionResponse, TextBlock
from .textutil import norm


def _score(a: str, b: str) -> float:
    return fuzz.partial_ratio(norm(a), norm(b))


def merge_extraction(art: ArtworkData, ocr_blocks: list[TextBlock], resp: Optional[ExtractionResponse], ocr_ok: bool) -> ArtworkData:
    """Snap each LLM-identified text to the best OCR block (OCR gives accurate boxes), keep LLM-only text as
    source='llm' (OCR could not read it), and carry over fields/logos/claims."""
    blocks = [b.model_copy() for b in ocr_blocks]
    if resp is None:
        art.text_blocks = blocks
        return art
    unsure = [norm(u) for u in resp.uncertain_text]
    for b in blocks:  # role assignment: best-matching LLM block wins; short OCR junk is ignored
        if len(norm(b.text)) < 3:
            continue
        best, best_s = None, 0.0
        for lb in resp.text_blocks:
            s = _score(b.text, lb.text)
            if s > best_s or (s == best_s and best is not None and abs(len(lb.text) - len(b.text)) < abs(len(best.text) - len(b.text))):
                best, best_s = lb, s
        if best is not None and best_s >= config.SNAP_MIN_SCORE:
            b.role, b.source = best.role, "both"
        if any(_score(b.text, u) >= 90 for u in unsure if u):
            b.uncertain = True
    unread: list[str] = []
    for lb in resp.text_blocks:  # LLM text that OCR never saw (or OCR missing entirely)
        seen = any(len(norm(b.text)) >= 3 and _score(b.text, lb.text) >= config.SNAP_MIN_SCORE for b in blocks)
        if seen or lb.bbox is None:
            continue
        blocks.append(TextBlock(id="", text=lb.text, bbox=lb.bbox, role=lb.role, source="llm",
                                ocr_confidence=0.0 if ocr_ok else None,
                                uncertain=any(_score(lb.text, u) >= 90 for u in unsure if u)))
        unread.append(lb.text)
    if unread and ocr_ok:
        art.extraction_notes.append(f"OCR could not read {len(unread)} text item(s) (e.g. '{unread[0][:40]}'); "
                                    "their positions come from the vision model.")
    blocks.sort(key=lambda b: (b.bbox.y, b.bbox.x))
    for i, b in enumerate(blocks, 1):
        b.id = f"t{i}"
    art.text_blocks, art.logos = blocks, resp.logos
    art.extracted_fields = {**resp.fields, "claims": resp.claims, "uncertain_text": resp.uncertain_text}
    return art


def extract_artwork(img: Image.Image, ocr_blocks: list[TextBlock], llm: LLMClient, image_path: str, dpi: int,
                    key_hint: str, ocr_ok: bool = True) -> ArtworkData:
    """Run the extraction prompt (cached/live) and merge with OCR."""
    art = ArtworkData(image_path=image_path, width_px=img.width, height_px=img.height, dpi=dpi)
    lines = "\n".join(f"- {b.text}" for b in ocr_blocks) or "(OCR unavailable)"
    resp: Optional[ExtractionResponse] = None
    try:
        resp = llm.call_json("extract", key_hint, EXTRACT.format(ocr_lines=lines), ExtractionResponse, image=img)
    except LLMUnavailable as e:
        art.extraction_notes.append(f"Vision model unavailable ({e}); using OCR text only.")
    if not ocr_ok:
        art.extraction_notes.append("Tesseract not installed: boxes come from the vision model and are approximate.")
    return merge_extraction(art, ocr_blocks, resp, ocr_ok)
