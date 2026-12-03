"""Load artwork (PNG/JPG/PDF) as a PIL image with a known DPI."""
from __future__ import annotations

import io
from pathlib import Path
from typing import Union

from PIL import Image

from . import config

Source = Union[str, Path, bytes]


def load_artwork(source: Source, filename: str = "", dpi_override: int | None = None) -> tuple[Image.Image, int]:
    """Return (RGB image, dpi). PDFs are rasterised at 300 DPI; images without DPI metadata assume 300."""
    name = (filename or (str(source) if not isinstance(source, bytes) else "")).lower()
    data = source if isinstance(source, bytes) else Path(source).read_bytes()
    if name.endswith(".pdf") or data[:4] == b"%PDF":
        import fitz  # PyMuPDF
        doc = fitz.open(stream=data, filetype="pdf")
        pix = doc[0].get_pixmap(dpi=config.DEFAULT_DPI)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        return img, dpi_override or config.DEFAULT_DPI
    img = Image.open(io.BytesIO(data))
    meta = img.info.get("dpi")
    dpi = int(round(meta[0])) if meta and meta[0] and meta[0] > 1 else config.DEFAULT_DPI
    return img.convert("RGB"), dpi_override or dpi
