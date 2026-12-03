"""Deterministic checks (code for facts) plus the cached-LLM judgment check."""
import math
from packguard.config import MIN_CONTRAST
from packguard.schemas import Finding

def font_mm(px_height: float, dpi: int = 300) -> float:
    """Text height in mm. Approximation: OCR line height is treated as the full text height."""
    return px_height / dpi * 25.4

def _rgb(h: str):
    h = h.lstrip("#"); return [int(h[i:i + 2], 16) for i in (0, 2, 4)]

def lab(h: str):
    f = lambda c: ((c / 255 + .055) / 1.055) ** 2.4 if c / 255 > .04045 else c / 255 / 12.92
    r, g, b = map(f, _rgb(h))
    x, y, z = (.4124*r+.3576*g+.1805*b)/.95047, .2126*r+.7152*g+.0722*b, (.0193*r+.1192*g+.9505*b)/1.08883
    t = lambda v: v ** (1/3) if v > .008856 else 7.787 * v + 16 / 116
    fx, fy, fz = t(x), t(y), t(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)

def delta_e(a: str, b: str) -> float:
    """CIE76 colour difference."""
    return math.dist(lab(a), lab(b))

def contrast(fg: str, bg: str) -> float:
    """WCAG contrast ratio."""
    L = lambda h: sum(w * (c/255/12.92 if c/255 <= .03928 else ((c/255+.055)/1.055)**2.4) for w, c in zip((.2126, .7152, .0722), _rgb(h)))
    hi, lo = sorted((L(fg), L(bg)), reverse=True)
    return (hi + .05) / (lo + .05)

def blk(x, role):
    return next((b for b in x["blocks"] if b["role"] == role), None)

def mk(r, status, conf, summary, exp="", obs="", b=None, fix="", det=True, absence=False, by="code"):
    return Finding(rule_id=r["id"], title=r["title"], severity=r["severity"], status=status, confidence=conf,
                   summary=summary, expected=str(exp), observed=str(obs), evidence=b["text"] if b else None,
                   suggested_fix=fix, deterministic=det, absence=absence, checked_by=by)

def present(r, x, a):
    b = blk(x, r["params"]["role"]); n = r["params"]["label"]
    return mk(r, "PASS", .95, f"{n} found.", n, "present", b) if b else \
        mk(r, "FAIL", .9, f"{n} not found.", n, "absent", fix=f"Add {n}.", absence=True)

def compare(r, x, a):
    p = r["params"]; b = blk(x, p["role"]); f = x["fields"]
    exp = {"qty": f"{a['net_quantity']['value']} {a['net_quantity']['unit']}", "mrp": f"{a['mrp']['value']}",
           "name": a["product_name"]}[p["key"]]
    obs = {"qty": f"{f['qty']} {f['unit']}", "mrp": f"{f['mrp']}", "name": f["product_name"]}[p["key"]]
    ok = obs == exp
    return mk(r, "PASS" if ok else "FAIL", .97, f"{p['key'].upper()} {'matches' if ok else 'differs'}: {obs} vs approved {exp}.",
              exp, obs, b, "" if ok else f"Change the printed value to {exp}.")

def font(r, x, a):
    p = r["params"]; b = blk(x, p["role"]); mm = font_mm(b["height_px"], x["dpi"]); ok = mm >= p["min_mm"]
    return mk(r, "PASS" if ok else "FAIL", .9, f"Text height ~{mm:.1f} mm (min {p['min_mm']} mm).",
              f">= {p['min_mm']} mm", f"~{mm:.1f} mm", b, "" if ok else f"Increase text to at least {p['min_mm']} mm.")

def allergen(r, x, a):
    need = bool(a["allergens"]); b = blk(x, "allergen")
    if need and not b and not x["fields"].get("allergen_statement"):
        return mk(r, "FAIL", .95, f"Allergen ({', '.join(a['allergens'])}) in ingredients but no 'Contains:' statement.",
                  "Contains: " + ", ".join(a["allergens"]), "absent", fix="Add 'Contains: Peanuts' below the ingredients.", absence=True)
    return mk(r, "PASS", .95, "Allergen statement present.", "Contains statement", "present", b)

def logo(r, x, a):
    bb = x["logos"].get(r["params"]["name"]); f = mk(r, "PASS" if bb else "FAIL", .9,
        f"{r['params']['name']} {'detected' if bb else 'missing'}.", "present", "present" if bb else "absent", absence=not bb)
    f.bbox = bb; return f

def color(r, x, a):
    p = r["params"]; obs = x["colors"]["brand"]; d = delta_e(obs, p["hex"]); ok = d <= p["tol"]
    return mk(r, "PASS" if ok else "FAIL", .88, f"Brand colour {obs} is dE {d:.1f} from {p['hex']} (tolerance {p['tol']}).",
              f"{p['hex']}, dE <= {p['tol']}", f"{obs}, dE {d:.1f}", blk(x, "brand"), "" if ok else f"Use {p['hex']}.")

def legibility(r, x, a):
    bs = [b for b in x["blocks"] if b["role"] in r["params"]["roles"]]
    w = min(bs, key=lambda b: contrast(b["fg"], b["bg"])); c = contrast(w["fg"], w["bg"])
    ok = c >= MIN_CONTRAST
    return mk(r, "PASS" if ok else "NEEDS_REVIEW", .95 if ok else .55, f"Lowest contrast {c:.1f}:1 on '{w['text']}'.",
              f">= {MIN_CONTRAST}:1", f"{c:.1f}:1", w, "" if ok else "Darken the text and re-check.")

def judgment(r, x, a):
    """Fuzzy rule: uses the (cached or live) LLM verdict; missing output -> NEEDS_REVIEW."""
    j = x.get("llm", {}).get(r["id"])
    if not j:
        return mk(r, "NEEDS_REVIEW", .3, "No LLM judgment available.", det=False, by="llm")
    f = mk(r, j["status"], j["confidence"], j["explanation"], "see rule", j["evidence"], fix=j["fix"], det=False, by="llm")
    f.evidence = j["evidence"]; return f

REGISTRY = dict(present=present, compare=compare, font=font, allergen=allergen, logo=logo, color=color,
                legibility=legibility, llm=judgment)
