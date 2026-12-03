"""Render a synthetic pack from extracted blocks and draw status boxes."""
from PIL import Image, ImageDraw, ImageFont
COL = {"FAIL": "#d92d20", "NEEDS_REVIEW": "#d97706", "PASS": "#16a34a"}

def render(x: dict, findings, show=("FAIL", "NEEDS_REVIEW", "PASS"), size=(1200, 800)) -> Image.Image:
    W, H = size; im = Image.new("RGB", size, "#FFF6E5"); d = ImageDraw.Draw(im)
    for b in x["blocks"]:
        bx, by, bw, bh = b["bbox"]
        d.rectangle([bx*W, by*H, (bx+bw)*W, (by+bh)*H], fill=b["bg"])
        d.text((bx*W, by*H), b["text"], fill=b["fg"], font=ImageFont.load_default(size=max(9, int(bh*H*.7))))
    for f in findings:
        if f.status in show and f.bbox:
            bx, by, bw, bh = f.bbox; c = COL[f.status]
            d.rectangle([bx*W-3, by*H-3, (bx+bw)*W+3, (by+bh)*H+3], outline=c, width=3)
            d.ellipse([bx*W-14, by*H-14, bx*W+8, by*H+8], fill=c)
            d.text((bx*W-10, by*H-12), str(f.id), fill="white")
    return im
