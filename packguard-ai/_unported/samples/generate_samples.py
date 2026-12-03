"""Generate the demo pack artwork (with planted errors + clean), rules, approved info, ground truth.

Run:  python -m samples.generate_samples
"""
from __future__ import annotations

import json
import random
import textwrap
from pathlib import Path

import matplotlib
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from samples.rules_data import RULES

OUT = Path(__file__).resolve().parent
W, H, DPI = 2400, 1600, 300
BRAND_OK, BRAND_OFF = "#E4572E", "#C94A27"
FONT_DIR = Path(matplotlib.get_data_path()) / "fonts" / "ttf"  # bundled DejaVu: no system fonts needed

APPROVED = {
    "product_name": "Masala Peanuts",
    "brand_name": "Crunchy Munch",
    "net_quantity": {"value": 200, "unit": "g"},
    "mrp": {"value": 55, "currency": "INR"},
    "ingredients": ["Peanuts (68%)", "Gram Flour", "Rice Flour", "Edible Vegetable Oil", "Spices & Condiments", "Salt"],
    "allergens": ["peanuts"],
    "manufacturer": {"name": "GreenLeaf Foods Pvt. Ltd.",
                     "address": "Plot 21, Industrial Estate, Pune 411019, Maharashtra, India"},
    "fssai_license": "12345678901234",
    "brand_hex": "#E4572E",
    "approved_claims": [],
    "country": "IN",
    "diet": "vegetarian",
}


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size)


def build(errors: bool) -> tuple[Image.Image, dict]:
    """Draw the pack. Returns (image, layout) where layout lists every text element with its pixel bbox."""
    img = Image.new("RGB", (W, H), "#FFF3E0")
    d = ImageDraw.Draw(img)
    d.rectangle([1200, 0, W, H], fill="#FFF9EF")
    d.line([1200, 0, 1200, H], fill="#D8C7A8", width=3)
    d.rectangle([0, 0, 1200, 40], fill=BRAND_OK)
    layout: dict = {"elements": [], "logos": [], "claims": [], "uncertain": []}

    def text(txt, xy, size, color="#2B2B2B", role="other", bold=False, uncertain=False, store=True):
        f = font(size, bold)
        d.text(xy, txt, font=f, fill=color, anchor="la")
        l, t, r, b = d.textbbox(xy, txt, font=f, anchor="la")
        if store:
            layout["elements"].append({"text": txt, "role": role, "bbox_px": [l, t, r, b], "uncertain": uncertain})
        return l, t, r, b

    def paragraph(txt, x, y, size, maxw, role, bold=False, gap=1.35):
        f = font(size, bold)
        words, lines, cur = txt.split(), [], ""
        for w in words:
            if d.textlength((cur + " " + w).strip(), font=f) <= maxw:
                cur = (cur + " " + w).strip()
            else:
                lines.append(cur); cur = w
        lines.append(cur)
        box = [10**6, 10**6, 0, 0]
        for i, ln in enumerate(lines):
            l, t, r, b = text(ln, (x, y + i * int(size * gap)), size, role=role, bold=bold, store=False)
            box = [min(box[0], l), min(box[1], t), max(box[2], r), max(box[3], b)]
        layout["elements"].append({"text": txt, "role": role, "bbox_px": box, "uncertain": False})
        return box[3]

    # ---------------- front panel ----------------
    brand_col = BRAND_OFF if errors else BRAND_OK
    text("Crunchy Munch", (80, 110), 112, brand_col, "brand", bold=True)
    text("Masala Peanuts", (80, 290), 66, "#4A2C10", "product_name", bold=True)
    # veg mark (green square with green dot) next to the product name
    vx, vy, vs = 720, 295, 64
    d.rectangle([vx, vy, vx + vs, vy + vs], outline="#1A7F37", width=6)
    d.ellipse([vx + 17, vy + 17, vx + vs - 17, vy + vs - 17], fill="#1A7F37")
    layout["logos"].append({"name": "veg_mark", "present": True, "bbox_px": [vx, vy, vx + vs, vy + vs]})
    if errors:
        claim = "100% Natural & Healthiest Snack"
        d.rounded_rectangle([60, 440, 1130, 520], radius=40, fill="#FDE0D6")
        text(claim, (90, 455), 46, "#7A2A12", "claim", bold=True)
        layout["claims"].append(claim)
        text("Good source of energy", (90, 560), 38, "#4A2C10", "claim")
        layout["claims"].append("Good source of energy")
    else:
        d.rounded_rectangle([60, 440, 1130, 520], radius=40, fill="#FDE0D6")
        text("Roasted. Crunchy. Tasty.", (90, 455), 46, "#7A2A12", "claim", bold=True)
    # peanut illustration
    rnd = random.Random(7)
    d.ellipse([160, 700, 1040, 1100], fill="#B5651D")
    d.ellipse([190, 680, 1010, 1000], fill="#D9A066")
    for _ in range(26):
        px, py = rnd.randint(250, 900), rnd.randint(720, 960)
        d.ellipse([px, py, px + 70, py + 44], fill="#C98A4B", outline="#8B5A2B", width=3)
        d.ellipse([px + 38, py + 4, px + 100, py + 48], fill="#C98A4B", outline="#8B5A2B", width=3)
    text(f"MRP \u20b9{60 if errors else 55} (incl. of all taxes)", (80, 1210), 44, "#222222", "mrp", bold=True)
    qty_size = 15 if errors else 34
    text(f"Net Qty: {250 if errors else 200} g", (80, 1330), qty_size, "#222222", "net_quantity")

    # ---------------- back panel ----------------
    bx = 1270
    text("Ingredients", (bx, 90), 30, "#222222", "other", bold=True)
    y = paragraph("Peanuts (68%), Gram Flour, Rice Flour, Edible Vegetable Oil, Spices & Condiments, Salt.",
                  bx, 140, 28, 1000, "ingredients")
    if not errors:
        text("Contains: Peanuts", (bx, y + 30), 30, "#222222", "allergen", bold=True)
    # nutrition table
    ty = 330
    d.rectangle([bx, ty, bx + 820, ty + 330], outline="#555555", width=3)
    text("Nutrition Information (per 100 g)", (bx + 20, ty + 15), 28, "#222222", "nutrition", bold=True)
    for i, (k, v) in enumerate([("Energy", "580 kcal"), ("Protein", "24 g"), ("Carbohydrate", "22 g"), ("Total Fat", "44 g")]):
        yy = ty + 80 + i * 56
        d.line([bx, yy - 8, bx + 820, yy - 8], fill="#999999", width=2)
        text(f"{k}   {v}", (bx + 20, yy), 26, "#222222", "nutrition")
    paragraph("Mfd. by: GreenLeaf Foods Pvt. Ltd., Plot 21, Industrial Estate, Pune 411019, Maharashtra, India",
              bx, 730, 26, 1000, "address")
    text("Best before 6 months from the date of packaging", (bx, 880), 26, "#222222", "best_before")
    text("Store in a cool and dry place.", (bx, 940), 24, "#222222", "other")
    # FSSAI logo + licence
    lx, ly = bx, 1250
    d.rounded_rectangle([lx, ly, lx + 190, ly + 90], radius=14, fill="#1B5E20")
    text("FSSAI", (lx + 24, ly + 18), 44, "#FFFFFF", "other", bold=True, store=False)
    layout["elements"].append({"text": "FSSAI", "role": "other", "bbox_px": [lx + 24, ly + 18, lx + 166, ly + 72], "uncertain": False})
    layout["logos"].append({"name": "fssai_logo", "present": True, "bbox_px": [lx, ly, lx + 190, ly + 90]})
    lic = "Lic. No. 12345678901234"
    if errors:  # low contrast + blur -> must be NEEDS_REVIEW, never a false FAIL
        patch = Image.new("RGB", (760, 100), "#FFF9EF")
        pd = ImageDraw.Draw(patch)
        pd.text((10, 20), lic, font=font(36), fill="#D3CCBF", anchor="la")
        l, t, r, b = pd.textbbox((10, 20), lic, font=font(36), anchor="la")
        patch = patch.filter(ImageFilter.GaussianBlur(2.2))
        img.paste(patch, (lx + 230, ly))
        layout["elements"].append({"text": lic, "role": "fssai_license",
                                   "bbox_px": [lx + 230 + l, ly + t, lx + 230 + r, ly + b], "uncertain": True})
        layout["uncertain"].append(lic)
    else:
        text(lic, (lx + 230, ly + 20), 36, "#222222", "fssai_license")
    return img, layout


def region(box, pad=6):
    l, t, r, b = box
    return [round((l - pad) / W, 4), round((t - pad) / H, 4), round((r - l + 2 * pad) / W, 4), round((b - t + 2 * pad) / H, 4)]


def role_box(layout, role, contains=None):
    for e in layout["elements"]:
        if e["role"] == role and (contains is None or contains in e["text"]):
            return e["bbox_px"]
    raise KeyError(role)


def make_rulebook_pdf(md_path: Path, pdf_path: Path) -> None:
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    ss, story = getSampleStyleSheet(), []
    for line in md_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            story.append(Spacer(1, 6)); continue
        txt = line.lstrip("#>- ").replace("**", "").replace("*", "").replace("&", "&amp;").replace("<", "&lt;")
        style = ss["Heading2"] if line.startswith("#") else ss["BodyText"]
        story.append(Paragraph(txt, style))
    SimpleDocTemplate(str(pdf_path), pagesize=(595, 842)).build(story)


def main() -> None:
    for name, errors in (("artwork_with_errors", True), ("artwork_clean", False)):
        img, layout = build(errors)
        img.save(OUT / f"{name}.png", dpi=(DPI, DPI))
        (OUT / f"{name}.layout.json").write_text(json.dumps(layout, indent=1, ensure_ascii=False), encoding="utf-8")
        if errors:
            lay = layout
    gt = {
        "artwork": "artwork_with_errors.png",
        "planted_errors": [
            {"id": 1, "rule_id": "R-QTY-02", "expected_status": "FAIL", "kind": "mismatch", "description": "Net quantity 250 g vs approved 200 g", "region": region(role_box(lay, "net_quantity"))},
            {"id": 2, "rule_id": "R-ALG-01", "expected_status": "FAIL", "kind": "absence", "description": "Peanut allergen statement missing", "region": region(role_box(lay, "ingredients"))},
            {"id": 3, "rule_id": "R-TYP-01", "expected_status": "FAIL", "kind": "font_size", "description": "Net quantity text ~1.2 mm (min 2.0 mm)", "region": region(role_box(lay, "net_quantity"))},
            {"id": 4, "rule_id": "R-COL-01", "expected_status": "FAIL", "kind": "color", "description": "Brand name #C94A27 vs #E4572E (DeltaE above tolerance)", "region": region(role_box(lay, "brand"))},
            {"id": 5, "rule_id": "R-MKT-01", "expected_status": "FAIL", "kind": "claim", "description": "'100% Natural & Healthiest Snack'", "region": region(role_box(lay, "claim", "100%"))},
            {"id": 6, "rule_id": "R-DAT-01", "expected_status": "FAIL", "kind": "mismatch", "description": "MRP 60 vs approved 55", "region": region(role_box(lay, "mrp"))},
            {"id": 7, "rule_id": "R-LOG-03", "expected_status": "NEEDS_REVIEW", "kind": "uncertain", "description": "FSSAI licence number blurry / low contrast", "region": region(role_box(lay, "fssai_license"))},
            {"id": 8, "rule_id": "R-MKT-02", "expected_status": "NEEDS_REVIEW", "kind": "uncertain", "description": "'Good source of energy' may need a nutrition basis", "region": region(role_box(lay, "claim", "Good source"))},
        ],
        "must_pass": ["R-LOG-01", "R-LOG-02", "R-ING-01", "R-MFR-01", "R-DAT-02", "R-DTE-01", "R-QTY-01", "R-TYP-02"],
        "clean_artwork": {"artwork": "artwork_clean.png", "expected_verdict": "READY"},
    }
    (OUT / "ground_truth.json").write_text(json.dumps(gt, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "approved_product_info.json").write_text(json.dumps(APPROVED, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "rules.json").write_text(json.dumps(RULES, indent=2, ensure_ascii=False), encoding="utf-8")
    make_rulebook_pdf(OUT / "rulebook.md", OUT / "rulebook.pdf")
    print("Samples written to", OUT)


if __name__ == "__main__":
    main()
