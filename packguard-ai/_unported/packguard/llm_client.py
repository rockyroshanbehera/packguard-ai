"""Provider-agnostic LLM wrapper: strict JSON, Pydantic validation, one retry, on-disk cache."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
from pathlib import Path
from typing import Optional, Protocol, Type, TypeVar

from PIL import Image
from pydantic import BaseModel, ValidationError

from . import config

T = TypeVar("T", bound=BaseModel)


class LLMUnavailable(RuntimeError):
    """No cached answer and no live backend (Demo mode miss, or missing API key)."""


class Backend(Protocol):
    provenance: str

    def complete(self, system: str, prompt: str, image_b64: Optional[str]) -> str: ...


class AnthropicBackend:
    """Claude (multimodal) via the anthropic SDK."""

    def __init__(self, model: str = config.LLM_MODEL, api_key: Optional[str] = None):
        import anthropic
        key = api_key or os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise LLMUnavailable("ANTHROPIC_API_KEY is not set")
        self.client, self.model = anthropic.Anthropic(api_key=key), model
        self.provenance = f"live:{model}"

    def complete(self, system: str, prompt: str, image_b64: Optional[str]) -> str:
        content: list[dict] = []
        if image_b64:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": image_b64}})
        content.append({"type": "text", "text": prompt})
        msg = self.client.messages.create(model=self.model, max_tokens=3000, system=system,
                                          messages=[{"role": "user", "content": content}])
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


class GeminiBackend:  # stub: shows where another provider plugs in
    provenance = "stub:gemini"

    def complete(self, system: str, prompt: str, image_b64: Optional[str]) -> str:
        raise NotImplementedError("Gemini adapter is a stub; implement complete() to enable it")


class OpenAIBackend(GeminiBackend):  # stub
    provenance = "stub:openai"


def image_hash(img: Optional[Image.Image]) -> str:
    return hashlib.sha256(img.convert("RGB").tobytes()).hexdigest()[:16] if img is not None else "noimage"


def _png_b64(img: Image.Image, max_side: int = 1800) -> str:
    im = img.copy()
    im.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def _extract_json(raw: str) -> dict:
    raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
    start, end = raw.find("{"), raw.rfind("}")
    return json.loads(raw[start:end + 1])


class LLMClient:
    """call_json() = cache lookup -> (live call -> validate -> retry once) -> cache write.

    The cache key is task + a stable key_hint (e.g. the rule id) + image hash + prompt version, so cached
    answers survive harmless prompt/OCR wording changes and Demo mode works offline.
    """

    def __init__(self, backend: Optional[Backend] = None, cache_dir: Path = config.CACHE_DIR,
                 model: str = config.LLM_MODEL, write_cache: bool = True):
        self.backend, self.cache_dir, self.model, self.write_cache = backend, Path(cache_dir), model, write_cache
        self.stats = {"hits": 0, "calls": 0, "misses": 0}

    @property
    def is_live(self) -> bool:
        return self.backend is not None

    def _path(self, task: str, key_hint: str, img: Optional[Image.Image]) -> Path:
        key = hashlib.sha256(f"{config.PROMPT_VERSION}|{task}|{key_hint}|{image_hash(img)}".encode()).hexdigest()[:20]
        return self.cache_dir / f"{task}-{key}.json"

    def call_json(self, task: str, key_hint: str, prompt: str, schema: Type[T],
                  image: Optional[Image.Image] = None, system: str = "") -> T:
        path = self._path(task, key_hint, image)
        if path.exists():
            self.stats["hits"] += 1
            return schema.model_validate(json.loads(path.read_text(encoding="utf-8"))["response"])
        if self.backend is None:
            self.stats["misses"] += 1
            raise LLMUnavailable(f"No cached LLM response for {task}/{key_hint} (Demo mode)")
        from .prompts import SYSTEM
        img_b64 = _png_b64(image) if image is not None else None
        last_err: Optional[Exception] = None
        for attempt in range(2):  # retry once on invalid JSON
            self.stats["calls"] += 1
            raw = self.backend.complete(system or SYSTEM, prompt if attempt == 0 else prompt + "\n\nReturn ONLY valid JSON.", img_b64)
            try:
                parsed = schema.model_validate(_extract_json(raw))
                break
            except (ValidationError, ValueError) as e:
                last_err = e
        else:
            raise LLMUnavailable(f"LLM returned invalid JSON twice: {last_err}")
        if self.write_cache:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"task": task, "key_hint": key_hint, "provenance": self.backend.provenance,
                                        "response": parsed.model_dump(mode="json")}, indent=1, ensure_ascii=False), encoding="utf-8")
        return parsed


def make_client(mode: str) -> LLMClient:
    """'demo' -> cache only. 'live' -> Anthropic backend (raises LLMUnavailable without a key)."""
    if mode == "live":
        return LLMClient(AnthropicBackend())
    return LLMClient(None)
