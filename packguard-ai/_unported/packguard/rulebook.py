"""Rulebook loading: parse free text into atomic rules, merge with curated structure, index for retrieval."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from . import config
from .schemas import Rule, RuleConversionResponse

_RULE_RE = re.compile(
    r"(?P<id>[A-Z]{1,3}-[A-Z]{2,4}-\d+)\s*·\s*(?P<title>.+?)\s*[—–]\s*(?P<text>.+?)\s*\(\s*(?P<sev>critical|major|minor)\s*\)",
    re.S)


def load_curated(path: Path = config.SAMPLES_DIR / "rules.json") -> list[Rule]:
    """Hand-curated structured rules, so Demo mode never depends on parsing."""
    return [Rule(**r) for r in json.loads(Path(path).read_text(encoding="utf-8"))]


def read_rulebook_text(data: bytes, filename: str) -> str:
    """Read .md/.txt/.pdf bytes as plain text."""
    if filename.lower().endswith(".pdf"):
        import fitz
        return "\n".join(p.get_text() for p in fitz.open(stream=data, filetype="pdf"))
    return data.decode("utf-8", errors="replace")


def parse_rule_statements(text: str) -> list[dict]:
    """Split rulebook text into atomic {id,title,text,severity} dicts (no LLM needed)."""
    flat = re.sub(r"[*_`]", "", text)
    flat = re.sub(r"\s+", " ", flat)
    return [dict(id=m["id"], title=m["title"].strip(), text=m["text"].strip(), severity=m["sev"])
            for m in _RULE_RE.finditer(flat)]


def rules_from_text(text: str, curated: Optional[list[Rule]] = None, llm=None) -> list[Rule]:
    """Parse text into Rules. Known ids reuse the curated structure; unknown ids go to the LLM (if available),
    otherwise become llm_judgment rules so a human still sees them."""
    curated_by_id = {r.id: r for r in (curated or [])}
    parsed = parse_rule_statements(text)
    rules: list[Rule] = []
    unknown = [p for p in parsed if p["id"] not in curated_by_id]
    converted: dict[str, Rule] = {}
    if unknown and llm is not None:
        try:
            from .prompts import RULE_CONVERT
            resp = llm.call_json("rule_convert", "|".join(p["id"] for p in unknown),
                                 RULE_CONVERT.format(text="\n".join(f"{p['id']} {p['title']}: {p['text']}" for p in unknown)),
                                 RuleConversionResponse)
            converted = {r.id: r for r in resp.rules}
        except Exception:  # LLM unavailable -> heuristic below
            pass
    for p in parsed:
        if p["id"] in curated_by_id:
            rules.append(curated_by_id[p["id"]])
        elif p["id"] in converted:
            rules.append(converted[p["id"]])
        else:
            rules.append(Rule(id=p["id"], title=p["title"], text=p["text"], category="mandatory_info",
                              severity=p["severity"], check_type="llm_judgment", source="uploaded rulebook"))
    return rules


def rules_for_regime(rules: list[Rule], regime_code: str) -> list[Rule]:
    return [r for r in rules if r.regime == regime_code]


class RuleIndex:
    """Tiny retrieval index over rule text. Sentence-transformers if installed, else TF-IDF."""

    def __init__(self, rules: list[Rule], extra_passages: Optional[list[str]] = None, use_embeddings: bool = True):
        self.items = [(r.id, f"{r.id} {r.title}. {r.text} ({r.source})") for r in rules]
        self.items += [("ref", p) for p in (extra_passages or [])]
        self.backend = "tfidf"
        texts = [t for _, t in self.items]
        self._st = None
        if use_embeddings:
            try:  # optional dependency
                from sentence_transformers import SentenceTransformer
                import numpy as np
                self._st = SentenceTransformer("all-MiniLM-L6-v2")
                self._emb = self._st.encode(texts, normalize_embeddings=True)
                self._np, self.backend = np, "embeddings"
            except Exception:
                self._st = None
        if self._st is None:
            from sklearn.feature_extraction.text import TfidfVectorizer
            self._vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english").fit(texts)
            self._mat = self._vec.transform(texts)

    def search(self, query: str, k: int = 3) -> list[tuple[str, str, float]]:
        """Return [(rule_id, passage, score)] best first."""
        if self._st is not None:
            scores = self._emb @ self._st.encode([query], normalize_embeddings=True)[0]
        else:
            scores = (self._mat @ self._vec.transform([query]).T).toarray().ravel()
        order = scores.argsort()[::-1][:k]
        return [(self.items[i][0], self.items[i][1], float(scores[i])) for i in order]
