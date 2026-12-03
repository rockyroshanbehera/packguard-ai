"""Code-based visual measurements: font height, colour (CIELAB DeltE), contrast (WCAG)."""
from __future__ import annotations

import numpy as np
from PIL import Image

from . import config
from .schemas import ArtworkData, BBox, ColorSample


def est_font_height_mm(px_height: float, dpi: float) -> float:
    """Approximate text height in mm: line-box pixel height / dpi * 25.4.

    Approximation: the OCR line box spans roughly ascender-to-descender of the glyphs present,
    which we treat as the nominal text height. It under-reads lines made only of lowercase letters
    without ascenders or descenders, so callers use the tallest line of a role.
    """
    return px_height / dpi * 25.4


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_hex(rgb) -> str:
    return "#{:02X}{:02X}{:02X}".format(*[int(round(c)) for c in rgb])


def rgb_to_lab(rgb) -> np.ndarray:
    """sRGB (0-255) -> CIELAB (D65). Works on (...,3) arrays."""
    c = np.asarray(rgb, dtype=float) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def delta_e76(rgb1, rgb2) -> float:
    """CIE76 colour difference."""
    return float(np.linalg.norm(rgb_to_lab(rgb1) - rgb_to_lab(rgb2)))


def _relative_luminance(rgb: np.ndarray) -> np.ndarray:
    c = np.asarray(rgb, dtype=float) / 255.0
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def contrast_ratio(rgb1, rgb2) -> float:
    """WCAG contrast ratio between two colours (1..21)."""
    l1, l2 = float(_relative_luminance(np.array(rgb1))), float(_relative_luminance(np.array(rgb2)))
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _crop(img: Image.Image, bbox: BBox, pad: int = 0) -> np.ndarray:
    l, t, r, b = bbox.to_px(img.width, img.height)
    return np.asarray(img.crop((max(0, l - pad), max(0, t - pad), min(img.width, r + pad), min(img.height, b + pad))).convert("RGB"))


def region_contrast(img: Image.Image, bbox: BBox) -> float:
    """Text/background contrast inside a box: darkest vs lightest 3% of pixels (by luminance)."""
    px = _crop(img, bbox).reshape(-1, 3)
    if len(px) < 4:
        return 21.0
    lum = _relative_luminance(px)
    order = np.argsort(lum)
    k = max(1, int(len(px) * 0.03))
    return contrast_ratio(px[order[:k]].mean(axis=0), px[order[-k:]].mean(axis=0))


def dominant_color(img: Image.Image, bbox: BBox) -> str:
    """Median colour of non-background pixels. Background = median of a ring around the box."""
    inner = _crop(img, bbox).reshape(-1, 3)
    outer = _crop(img, bbox, pad=12)
    ring = np.concatenate([outer[:6].reshape(-1, 3), outer[-6:].reshape(-1, 3)])
    bg = np.median(ring, axis=0)
    dist = np.linalg.norm(rgb_to_lab(inner) - rgb_to_lab(bg), axis=1)
    ink = inner[dist > 25]
    return rgb_to_hex(np.median(ink if len(ink) else inner, axis=0))


def green_fraction(img: Image.Image, bbox: BBox) -> float:
    """Fraction of 'green' pixels in a box (used to confirm a veg mark really is green)."""
    px = _crop(img, bbox, pad=2).reshape(-1, 3).astype(int)
    if not len(px):
        return 0.0
    green = (px[:, 1] > px[:, 0] + 25) & (px[:, 1] > px[:, 2] + 25)
    return float(green.mean())


def analyze(img: Image.Image, art: ArtworkData, color_roles: list[str]) -> ArtworkData:
    """Fill font height + contrast for every block, and colour samples for the requested roles."""
    for b in art.text_blocks:
        px_h = b.bbox.h * img.height
        b.est_font_height_mm = round(est_font_height_mm(px_h, art.dpi), 2)
        b.contrast_ratio = round(region_contrast(img, b.bbox), 2)
    art.colors = []
    for role in color_roles:
        for b in art.text_blocks:
            if b.role == role:
                art.colors.append(ColorSample(element_name=role, bbox=b.bbox, dominant_hex=dominant_color(img, b.bbox)))
                break
    return art
