"""Shared context + Finding builder for all checkers."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from PIL import Image
from rapidfuzz import fuzz

from .. import config
from ..schemas import ArtworkData, BBox, Finding, Rule, TextBlock


@dataclass
class CheckContext:
    art: ArtworkData
    approved: dict[str, Any]
    img: Optional[Image.Image] = None
    llm: Any = None
    th: config.Thresholds = field(default_factory=config.Thresholds)
    ocr_ok: bool = True

    def blocks(self, *roles: str) -> list[TextBlock]:
        return [b for b in self.art.text_blocks if b.role in roles]

    def ocr_blocks(self) -> list[TextBlock]:
        """Blocks actually read by OCR (used as the independent 'second reader')."""
        return [b for b in self.art.text_blocks if b.source in ("ocr", "both")]

    def field(self, key: str) -> Any:
        return self.art.extracted_fields.get(key)

    def logo(self, name: str):
        return next((l for l in self.art.logos if l.name == name), None)

    def has_text(self, pattern: str, ocr_only: bool = False) -> Optional[TextBlock]:
        import re
        for b in (self.ocr_blocks() if ocr_only else self.art.text_blocks):
            if re.search(pattern, b.text, re.I):
                return b
        return None


def make_finding(rule: Rule, status: str, confidence: float, summary: str, explanation: str, *,
                 expected: str = "", observed: str = "", evidence_text: str = "",
                 block: Optional[TextBlock] = None, bbox: Optional[BBox] = None, fix: str = "",
                 absence: bool = False, corroborated: bool = False, by: str = "code") -> Finding:
    """Build a Finding carrying the rule's id/title/text/severity."""
    return Finding(
        rule_id=rule.id, rule_title=rule.title, rule_text=rule.text, status=status, severity=rule.severity,
        confidence=round(confidence, 2), summary=summary, explanation=explanation, expected_value=expected,
        observed_value=observed, evidence_text=evidence_text or (block.text if block else ""),
        evidence_bbox=bbox or (block.bbox if block else None), evidence_block_id=block.id if block else None,
        suggested_fix=fix or ("None" if status == "PASS" else ""), is_absence=absence,
        corroborated=corroborated or bool(block and block.source == "both"), checked_by=by)


def fuzzy(a: str, b: str) -> float:
    return fuzz.partial_ratio(a.lower(), b.lower())
