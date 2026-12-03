"""Code-only checks. Numbers, units, string equality, thresholds and presence are never left to an LLM."""
from __future__ import annotations

import re

from .. import config, visual_analysis as va
from ..schemas import BBox, Finding, Rule, TextBlock
from ..textutil import (find_license_digits, fmt_qty, norm, parse_money, parse_quantity, reconcile_currency,
                        to_base_units)
from .context import CheckContext, fuzzy, make_finding

METRIC = {"g", "kg", "ml", "l"}


# ---------------------------------------------------------------- helpers
def _absence_vote(rule: Rule, label: str, ocr_found: bool, llm_found: bool, fix: str, anchor: TextBlock | None = None,
                  expected: str = "") -> Finding:
    """Absence is a FAIL only when OCR *and* the vision model agree the item is missing."""
    if not ocr_found and not llm_found:
        return make_finding(rule, "FAIL", 0.92, f"{label} not found anywhere on the pack.",
                            f"Neither OCR nor the vision model found {label.lower()}. {rule.text}",
                            expected=expected or label, observed="(absent)", block=anchor, fix=fix, absence=True, by="code+llm")
    return make_finding(rule, "NEEDS_REVIEW", 0.55, f"{label}: OCR and the vision model disagree.",
                        f"One reader found {label.lower()} and the other did not, so we cannot call it missing.",
                        expected=expected or label, observed="(disputed)", block=anchor, fix="Check the artwork manually.",
                        absence=True, by="code+llm")


def _qty_from_block(b: TextBlock):
    q = parse_quantity(b.text)
    return (q, b) if q else None


def _find_quantity(ctx: CheckContext):
    """(value, unit, block, corroborated, note) for the net quantity, reading OCR text and the vision model."""
    cands = [b for b in ctx.blocks("net_quantity")] or [b for b in ctx.art.text_blocks
                                                       if re.search(r"net\s*(qty|quantity|wt|weight|content)", b.text, re.I)]
    ocr_q, blk = None, None
    for b in cands:
        if b.source in ("ocr", "both") and parse_quantity(b.text):
            ocr_q, blk = parse_quantity(b.text), b
            break
    if blk is None and cands:
        blk = cands[0]
    llm_v, llm_u = ctx.field("net_quantity_value"), ctx.field("net_quantity_unit")
    llm_q = (float(llm_v), str(llm_u).lower()) if llm_v is not None and llm_u else None
    return ocr_q, llm_q, blk


# ---------------------------------------------------------------- presence
def check_presence(rule: Rule, ctx: CheckContext) -> list[Finding]:
    kind = rule.params.get("kind")
    art, ap = ctx.art, ctx.approved
    if kind == "net_quantity":
        ocr_q, llm_q, blk = _find_quantity(ctx)
        q = ocr_q or llm_q
        if not q or blk is None:
            return [_absence_vote(rule, "Net quantity", ocr_q is not None, llm_q is not None, "Add the net quantity on the front panel.")]
        unit_ok = to_base_units(*q)[1] in METRIC
        if not unit_ok:
            return [make_finding(rule, "FAIL", 0.9, f"Net quantity uses a non-metric unit ({q[1]}).",
                                 "The rule requires metric units (g/kg/ml/L).", expected="g/kg/ml/L", observed=q[1], block=blk,
                                 fix="Declare the net quantity in metric units.")]
        if blk.bbox.cx >= 0.5:
            return [make_finding(rule, "NEEDS_REVIEW", 0.6, "Net quantity found, but not on the left (front) half of the artwork.",
                                 "We assume the front panel is the left half; the layout of this artwork is unknown, so a human should confirm.",
                                 expected="front panel", observed="right half", block=blk, fix="Confirm the quantity is on the front panel.")]
        return [make_finding(rule, "PASS", 0.95, f"Net quantity {fmt_qty(*q)} present on the front panel.",
                             "A metric net quantity was found on the front panel.", expected="metric, front panel", observed=fmt_qty(*q), block=blk)]
    if kind == "ingredients":
        b = ctx.blocks("ingredients")
        b = b[0] if b else ctx.has_text(r"^\s*ingredients", )
        ocr_found = bool(ctx.has_text(r"ingredients", ocr_only=True)) or any(x.role == "ingredients" and x.source != "llm" for x in art.text_blocks)
        llm_found = bool(ctx.field("ingredients_text"))
        if b and (ocr_found or llm_found):
            return [make_finding(rule, "PASS", 0.95, "Ingredient list present.", "An ingredient list was found.",
                                 expected="Ingredient list", observed="Present", block=b)]
        return [_absence_vote(rule, "Ingredient list", ocr_found, llm_found, "Add the ingredient list.")]
    if kind == "allergen":
        return [_check_allergen(rule, ctx)]
    if kind == "manufacturer":
        name = ap.get("manufacturer", {}).get("name", "")
        b = ctx.blocks("address")
        b = b[0] if b else None
        if b is None:
            return [_absence_vote(rule, "Manufacturer name and address", bool(ctx.has_text(r"mfd|manufactur|marketed", True)),
                                  bool(ctx.field("manufacturer_address")), "Add manufacturer name and address.")]
        if name and fuzzy(name, " ".join(x.text for x in ctx.blocks("address"))) < 85:
            return [make_finding(rule, "NEEDS_REVIEW", 0.6, "Manufacturer block found but the name differs from approved info.",
                                 f"Approved manufacturer is '{name}'.", expected=name, observed=b.text, block=b, fix="Verify manufacturer name.")]
        return [make_finding(rule, "PASS", 0.95, "Manufacturer name and address present.", "Manufacturer details were found and match approved info.",
                             expected=name or "Manufacturer + address", observed=b.text[:80], block=b)]
    if kind == "best_before":
        b = ctx.blocks("best_before", "mfg_date")
        b = b[0] if b else ctx.has_text(r"best\s*before|use\s*by|expiry|use before")
        if b:
            return [make_finding(rule, "PASS", 0.95, "Best-before / use-by statement present.", "A date-marking statement was found.",
                                 expected="Best before / Use by", observed=b.text[:60], block=b)]
        return [_absence_vote(rule, "Best-before statement", bool(ctx.has_text(r"best\s*before|use\s*by", True)),
                              bool(ctx.field("best_before_text")), "Add a 'Best before' or 'Use by' statement.")]
    if kind == "product_name":
        b = ctx.blocks("product_name")
        if b:
            return [make_finding(rule, "PASS", 0.9, "Statement of identity present.", "A product name was found.", expected="Common name",
                                 observed=b[0].text, block=b[0])]
        return [_absence_vote(rule, "Statement of identity", False, bool(ctx.field("product_name")), "Add the product's common name.")]
    if kind == "nutrition_facts":
        b = ctx.has_text(r"nutrition\s*(facts|information)")
        if b:
            return [make_finding(rule, "PASS", 0.9, "Nutrition panel present.", "A nutrition panel was found.", expected="Nutrition Facts",
                                 observed=b.text, block=b)]
        return [_absence_vote(rule, "Nutrition Facts panel", False, False, "Add a Nutrition Facts panel.")]
    if kind == "net_quantity_dual":
        b = ctx.blocks("net_quantity")
        txt = " ".join(x.text for x in b) or ""
        metric, customary = bool(re.search(r"\d\s*(g|kg|ml|l)\b", txt, re.I)), bool(re.search(r"\d\s*(oz|lb|fl)", txt, re.I))
        if metric and customary:
            return [make_finding(rule, "PASS", 0.9, "Net contents in both metric and US customary.", "Both unit systems found.", block=b[0])]
        return [make_finding(rule, "FAIL", 0.85, "Net contents not shown in both metric and US customary units.",
                             "US labelling expects both unit systems.", expected="g/ml and oz/fl oz", observed=txt or "(absent)",
                             block=b[0] if b else None, fix="Add the US customary equivalent (oz / fl oz).", absence=not b)]
    return [make_finding(rule, "NEEDS_REVIEW", 0.3, f"Unknown presence check '{kind}'.", "This rule type is not implemented; a human must check it.")]


def _check_allergen(rule: Rule, ctx: CheckContext) -> Finding:
    ing_blocks = ctx.blocks("ingredients")
    ing_text = (ctx.field("ingredients_text") or " ".join(b.text for b in ing_blocks)).lower()
    present = sorted({a for a in config.KNOWN_ALLERGENS if a in ing_text})
    anchor = ing_blocks[-1] if ing_blocks else None
    if not present:
        return make_finding(rule, "PASS", 0.85, "No known allergen in the ingredient list; no declaration needed.",
                            "We scanned the ingredient list for known allergens and found none.", expected="n/a",
                            observed="No known allergen", block=anchor)
    stmt_block = ctx.blocks("allergen")
    stmt_block = stmt_block[0] if stmt_block else ctx.has_text(r"\bcontains\s*:")
    ocr_found = bool(ctx.has_text(r"\bcontains\s*:", ocr_only=True))
    llm_found = bool(ctx.field("allergen_statement")) or bool(stmt_block and stmt_block.source != "ocr")
    exp = f"Contains: {', '.join(present).title()}"
    if stmt_block and (ocr_found or llm_found):
        missing = [a for a in present if a not in stmt_block.text.lower()]
        if missing:
            return make_finding(rule, "FAIL", 0.9, f"Allergen statement omits: {', '.join(missing)}.",
                                "The declaration does not list every allergen found in the ingredients.", expected=exp,
                                observed=stmt_block.text, block=stmt_block, fix=f"Add {', '.join(missing)} to the 'Contains' statement.")
        return make_finding(rule, "PASS", 0.95, "Allergen declaration present and complete.", f"'{stmt_block.text}' covers {', '.join(present)}.",
                            expected=exp, observed=stmt_block.text, block=stmt_block)
    f = _absence_vote(rule, "Allergen declaration", ocr_found, llm_found, f"Add '{exp}' directly below the ingredient list.", anchor, exp)
    f.explanation = (f"The ingredient list contains {', '.join(present)} (a known allergen) but no 'Contains:' statement was found. "
                     f"The rule requires one. Missing it can harm allergic consumers.")
    return f


# ---------------------------------------------------------------- match
def check_match(rule: Rule, ctx: CheckContext) -> list[Finding]:
    fld, ap = rule.params.get("field"), ctx.approved
    if fld == "net_quantity":
        ocr_q, llm_q, blk = _find_quantity(ctx)
        a = ap["net_quantity"]
        exp = fmt_qty(a["value"], a["unit"])
        if not (ocr_q or llm_q) or blk is None:
            return [make_finding(rule, "NEEDS_REVIEW", 0.4, "Net quantity could not be read.", "Neither reader produced a quantity.",
                                 expected=exp, observed="(unreadable)", fix="Check manually.")]
        if ocr_q and llm_q and to_base_units(*ocr_q) != to_base_units(*llm_q):
            return [make_finding(rule, "NEEDS_REVIEW", 0.5, f"Readers disagree: OCR '{fmt_qty(*ocr_q)}' vs vision '{fmt_qty(*llm_q)}'.",
                                 "Two independent readers saw different values, so we do not raise a definite failure.",
                                 expected=exp, observed=f"{fmt_qty(*ocr_q)} / {fmt_qty(*llm_q)}", block=blk, fix="Zoom in and read it manually.")]
        q = ocr_q or llm_q
        corro = bool(ocr_q and llm_q)
        got = fmt_qty(*q)
        if to_base_units(*q) == to_base_units(a["value"], a["unit"]):
            return [make_finding(rule, "PASS", 0.97 if corro else 0.8, f"Net quantity {got} matches approved info.",
                                 "Printed value equals the approved value.", expected=exp, observed=got, block=blk, corroborated=corro)]
        return [make_finding(rule, "FAIL", 0.98 if corro else 0.75, f"Net quantity reads {got}; approved info says {exp}.",
                             f"The pack prints {got} but the approved product sheet specifies {exp}. Customers would be misled about contents.",
                             expected=exp, observed=got, block=blk, fix=f"Change the printed net quantity to '{exp}'.", corroborated=corro,
                             by="code+llm" if corro else "code")]
    if fld == "mrp":
        return [_check_mrp(rule, ctx)]
    if fld == "product_name":
        b = ctx.blocks("product_name")
        exp = ap["product_name"]
        if not b:
            return [make_finding(rule, "NEEDS_REVIEW", 0.4, "Product name block not identified.", "We could not locate the product name.", expected=exp,
                                 observed="(not found)")]
        got = b[0].text
        llm_name = ctx.field("product_name")
        if norm(got) == norm(exp) or (llm_name and norm(llm_name) == norm(exp) and fuzzy(exp, got) >= 90):
            return [make_finding(rule, "PASS", 0.97, f"Product name '{exp}' matches approved info.", "Exact match after normalising case and spacing.",
                                 expected=exp, observed=got, block=b[0])]
        if fuzzy(exp, got) >= 90:  # OCR noise such as a stray bracket
            return [make_finding(rule, "PASS", 0.85, f"Product name matches approved info (minor OCR noise: '{got}').",
                                 "Near-exact match; differences look like OCR noise.", expected=exp, observed=got, block=b[0])]
        return [make_finding(rule, "FAIL", 0.9, f"Product name '{got}' differs from approved '{exp}'.", "The printed name must match exactly.",
                             expected=exp, observed=got, block=b[0], fix=f"Use the approved name '{exp}'.")]
    return [make_finding(rule, "NEEDS_REVIEW", 0.3, f"Unknown match field '{fld}'.", "Not implemented; check manually.")]


def _check_mrp(rule: Rule, ctx: CheckContext) -> Finding:
    exp_val = float(ctx.approved["mrp"]["value"])
    llm_val = ctx.field("mrp")
    llm_val = float(llm_val) if llm_val is not None else None
    occ = [(b, parse_money(b.text)) for b in ctx.art.text_blocks if re.search(r"\bMRP\b", b.text, re.I)]
    occ = [(b, v) for b, v in occ if v is not None]
    if not occ and llm_val is None:
        return make_finding(rule, "NEEDS_REVIEW", 0.4, "MRP not found.", "No MRP could be read from the artwork.", expected=f"{exp_val:g}", observed="(absent)")
    # reconcile each OCR reading with the vision model (rupee glyph is often misread as a digit)
    vals = []
    for b, v in occ:
        vals.append((b, llm_val if reconcile_currency(v, llm_val) else v, reconcile_currency(v, llm_val)))
    if not occ:
        vals = [(None, llm_val, False)]
    distinct = sorted({v for _, v, _ in vals})
    if len(distinct) > 1:
        return make_finding(rule, "FAIL", 0.9, f"MRP is inconsistent across the pack: {', '.join(f'{d:g}' for d in distinct)}.",
                            "The same MRP must appear identically everywhere.", expected=f"{exp_val:g}", observed=", ".join(f"{d:g}" for d in distinct),
                            block=vals[0][0], fix="Make every MRP identical to the approved value.")
    b, v, corro = vals[0]
    if v == exp_val:
        return make_finding(rule, "PASS", 0.95 if corro else 0.8, f"MRP {v:g} matches approved info.", "Printed MRP equals the approved MRP.",
                            expected=f"{exp_val:g}", observed=f"{v:g}", block=b, corroborated=corro)
    return make_finding(rule, "FAIL", 0.97 if corro else 0.75, f"MRP reads {v:g}; approved MRP is {exp_val:g}.",
                        f"The pack shows MRP {v:g} while the approved sheet says {exp_val:g}. A wrong price is a legal and commercial risk.",
                        expected=f"{exp_val:g}", observed=f"{v:g}", block=b, fix=f"Correct the MRP to {exp_val:g}.", corroborated=corro,
                        by="code+llm" if corro else "code")


# ---------------------------------------------------------------- font size
def check_font_size(rule: Rule, ctx: CheckContext) -> list[Finding]:
    """Compare estimated text height (mm) with the minimum. Uses the tallest line of each role."""
    min_mm = float(rule.params["min_font_mm"])
    worst = None
    for role in rule.params["roles"]:
        bl = [b for b in ctx.blocks(role) if b.est_font_height_mm]
        if not bl:
            continue
        top = max(bl, key=lambda b: b.est_font_height_mm)
        if worst is None or top.est_font_height_mm < worst[1].est_font_height_mm:
            worst = (role, top)
    if worst is None:
        return [make_finding(rule, "NEEDS_REVIEW", 0.4, "No text of the required roles was found to measure.",
                             "Without text we cannot measure its height; presence rules cover missing text.", expected=f">= {min_mm} mm", observed="(none)")]
    role, b = worst
    mm = b.est_font_height_mm
    exp, obs = f">= {min_mm:g} mm", f"≈ {mm:.1f} mm"
    px_h = b.bbox.h * ctx.art.height_px
    if mm >= min_mm:
        return [make_finding(rule, "PASS", 0.85, f"Smallest {role.replace('_', ' ')} text is ≈ {mm:.1f} mm (min {min_mm:g} mm).",
                             f"Height estimated from the OCR line box at {ctx.art.dpi} DPI.", expected=exp, observed=obs, block=b)]
    if mm >= 0.95 * min_mm:
        return [make_finding(rule, "NEEDS_REVIEW", 0.6, f"{role.replace('_', ' ').title()} text is ≈ {mm:.1f} mm, within measurement error of {min_mm:g} mm.",
                             "Our height estimate is approximate (OCR line box), so a borderline value needs a human.", expected=exp, observed=obs, block=b,
                             fix="Measure in the design file.")]
    conf = 0.9
    if (b.ocr_confidence is not None and b.ocr_confidence < 70) or px_h < 10:
        conf = 0.7  # tiny / poorly read text -> less sure about the measurement
    return [make_finding(rule, "FAIL", conf, f"{role.replace('_', ' ').title()} text is ≈ {mm:.1f} mm; minimum is {min_mm:g} mm.",
                         f"We measured the text line at about {mm:.1f} mm tall ({px_h:.0f} px at {ctx.art.dpi} DPI) but the rule requires at least {min_mm:g} mm.",
                         expected=exp, observed=obs, block=b, fix=f"Increase the {role.replace('_', ' ')} text to at least {min_mm:g} mm.")]


# ---------------------------------------------------------------- colour / contrast
def check_color(rule: Rule, ctx: CheckContext) -> list[Finding]:
    if rule.params.get("measure") == "contrast":
        return [_check_contrast(rule, ctx)]
    role, brand = rule.params["role"], rule.params.get("brand_hex") or ctx.approved.get("brand_hex")
    tol = float(rule.params["tolerance_deltaE"])
    sample = next((c for c in ctx.art.colors if c.element_name == role), None)
    blk = next(iter(ctx.blocks(role)), None)
    if sample is None:
        return [make_finding(rule, "NEEDS_REVIEW", 0.4, f"No '{role}' element found to sample.", "Cannot measure colour without the element.", expected=brand)]
    de = va.delta_e76(va.hex_to_rgb(sample.dominant_hex), va.hex_to_rgb(brand))
    exp, obs = f"{brand} (ΔE ≤ {tol:g})", f"{sample.dominant_hex} (ΔE {de:.1f})"
    if de <= tol:
        return [make_finding(rule, "PASS", 0.93, f"Brand colour {sample.dominant_hex} is within tolerance (ΔE {de:.1f}).",
                             "Colour difference measured in CIELAB (CIE76).", expected=exp, observed=obs, block=blk, bbox=sample.bbox)]
    if de <= tol + ctx.th.color_review_margin:
        return [make_finding(rule, "NEEDS_REVIEW", 0.65, f"Brand colour is borderline (ΔE {de:.1f} vs tolerance {tol:g}).",
                             "Within the review band: print and screen variation could explain it.", expected=exp, observed=obs, block=blk,
                             bbox=sample.bbox, fix="Compare against a physical colour proof.")]
    return [make_finding(rule, "FAIL", 0.9, f"Brand colour is {sample.dominant_hex}, ΔE {de:.1f} from {brand} (limit {tol:g}).",
                         f"The sampled colour differs from the brand colour by ΔE {de:.1f}, above the tolerance of {tol:g}, so the brand would look visibly off.",
                         expected=exp, observed=obs, block=blk, bbox=sample.bbox, fix=f"Use the exact brand colour {brand}.")]


def _check_contrast(rule: Rule, ctx: CheckContext) -> Finding:
    thr = float(rule.params.get("min_ratio", ctx.th.min_contrast))
    cand = [b for b in ctx.art.text_blocks if b.role in config.MANDATORY_ROLES and b.contrast_ratio is not None]
    if not cand:
        return make_finding(rule, "NEEDS_REVIEW", 0.4, "No mandatory text found to measure contrast.", "Nothing to measure.", expected=f"≥ {thr:g}:1")
    low = min(cand, key=lambda b: b.contrast_ratio)
    if low.contrast_ratio >= thr:
        return make_finding(rule, "PASS", 0.9, f"All mandatory text has contrast ≥ {thr:g}:1 (lowest {low.contrast_ratio:.1f}:1).",
                            "WCAG contrast ratio measured per text block.", expected=f"≥ {thr:g}:1", observed=f"{low.contrast_ratio:.1f}:1", block=low)
    return make_finding(rule, "NEEDS_REVIEW", 0.7, f"Low contrast ({low.contrast_ratio:.1f}:1) on '{low.text[:40]}'.",
                        "Very low contrast can make mandatory text unreadable in print, but the rule asks for human review rather than an automatic failure.",
                        expected=f"≥ {thr:g}:1", observed=f"{low.contrast_ratio:.1f}:1", block=low, fix="Darken the text or lighten the background.")


# ---------------------------------------------------------------- logos / licence
def check_logo(rule: Rule, ctx: CheckContext) -> list[Finding]:
    which = rule.params.get("logo")
    if which == "veg_mark":
        return [_check_veg(rule, ctx)]
    if which == "fssai_logo":
        return [_check_fssai_logo(rule, ctx)]
    if which == "fssai_license":
        return [_check_license(rule, ctx)]
    return [make_finding(rule, "NEEDS_REVIEW", 0.3, f"Unknown logo check '{which}'.", "Not implemented.")]


def _check_veg(rule: Rule, ctx: CheckContext) -> Finding:
    if ctx.approved.get("diet") != "vegetarian":
        return make_finding(rule, "PASS", 0.8, "Product is not vegetarian; veg mark not required.", "Approved info says otherwise.", expected="n/a", observed="n/a")
    name = next(iter(ctx.blocks("product_name")), None)
    lg = ctx.logo("veg_mark")
    green = va.green_fraction(ctx.img, lg.bbox) if (ctx.img is not None and lg and lg.present and lg.bbox) else None
    if lg and lg.present and lg.bbox and (green is None or green >= 0.02):
        if name and (abs(lg.bbox.cx - name.bbox.cx) > 0.3 or abs((lg.bbox.y + lg.bbox.h / 2) - (name.bbox.y + name.bbox.h / 2)) > 0.1):
            return make_finding(rule, "NEEDS_REVIEW", 0.6, "Veg mark found but not close to the product name.", "The rule asks for it near the product name.",
                                expected="near product name", observed="elsewhere", bbox=lg.bbox, fix="Move the veg mark next to the product name.")
        return make_finding(rule, "PASS", 0.93, "Green veg mark present near the product name.",
                            "The vision model located the mark and the pixels in that box are green." if green is not None else "The vision model located the mark.",
                            expected="Green veg mark", observed="Present", bbox=lg.bbox, evidence_text="veg mark", corroborated=green is not None)
    scan = None
    if ctx.img is not None and name:  # code-only scan to the right of the product name
        scan = BBox(x=min(0.95, name.bbox.x + name.bbox.w), y=name.bbox.y - 0.02, w=0.1, h=name.bbox.h + 0.04)
        if va.green_fraction(ctx.img, scan) >= 0.02:
            return make_finding(rule, "NEEDS_REVIEW", 0.6, "Green shape next to the product name, but the vision model did not confirm a veg mark.",
                                "Pixels suggest a green mark; the second reader disagrees.", expected="Green veg mark", observed="Unconfirmed", bbox=scan,
                                fix="Check the veg mark manually.")
    return make_finding(rule, "FAIL", 0.88, "No vegetarian green-dot mark found near the product name.",
                        "The product is vegetarian per approved info, but neither the vision model nor a pixel scan found a veg mark.",
                        expected="Green veg mark", observed="(absent)", bbox=scan, fix="Add the green veg mark next to the product name.", absence=True, by="code+llm")


def _check_fssai_logo(rule: Rule, ctx: CheckContext) -> Finding:
    lg = ctx.logo("fssai_logo")
    ocr_txt = next((b for b in ctx.ocr_blocks() if fuzzy("fssai", b.text) >= 70 and len(b.text) >= 4), None)
    pix = bool(lg and lg.present and lg.bbox and ctx.img is not None and va.green_fraction(ctx.img, lg.bbox) >= 0.25)
    llm_found = bool(lg and lg.present)
    if llm_found and (ocr_txt or pix):
        return make_finding(rule, "PASS", 0.92, "FSSAI logo present.", "The vision model found the logo and OCR text or logo colour corroborates it.",
                            expected="FSSAI logo", observed="Present", bbox=lg.bbox if lg else None, evidence_text="FSSAI logo", corroborated=True)
    if llm_found or ocr_txt:
        return make_finding(rule, "NEEDS_REVIEW", 0.55, "FSSAI logo only partly confirmed.", "Only one of the two readers found it.", expected="FSSAI logo",
                            observed="Unconfirmed", bbox=lg.bbox if lg else None, fix="Check the logo manually.")
    return make_finding(rule, "FAIL", 0.9, "FSSAI logo not found.", "Neither the vision model nor OCR found an FSSAI logo.", expected="FSSAI logo",
                        observed="(absent)", fix="Add the FSSAI logo.", absence=True, by="code+llm")


def _check_license(rule: Rule, ctx: CheckContext) -> Finding:
    digits_n = int(rule.params.get("digits", 14))
    approved = str(ctx.approved.get("fssai_license", ""))
    blk = next(iter(ctx.blocks("fssai_license")), None)
    llm_num = re.sub(r"\D", "", str(ctx.field("fssai_number") or ""))
    exp = f"{digits_n}-digit licence {approved}"
    if blk is None and not llm_num:
        return make_finding(rule, "FAIL", 0.9, "FSSAI licence number not found.", "No licence number was found by OCR or the vision model.", expected=exp,
                            observed="(absent)", fix="Print the 14-digit FSSAI licence number.", absence=True, by="code+llm")
    if blk is None:
        return make_finding(rule, "NEEDS_REVIEW", 0.5, "Vision model reports a licence number that OCR could not locate.", "We cannot ground it on the image.",
                            expected=exp, observed=llm_num or "?", fix="Check manually.")
    unreliable = (blk.uncertain or (blk.ocr_confidence is not None and blk.ocr_confidence < ctx.th.min_ocr_confidence)
                  or (blk.contrast_ratio is not None and blk.contrast_ratio < ctx.th.min_contrast))
    ocr_num = find_license_digits(blk.text) if blk.source in ("ocr", "both") else None
    if unreliable:
        why = []
        if blk.uncertain: why.append("flagged blurry by the vision model")
        if blk.contrast_ratio is not None and blk.contrast_ratio < ctx.th.min_contrast: why.append(f"contrast {blk.contrast_ratio:.1f}:1")
        if blk.ocr_confidence is not None and blk.ocr_confidence < ctx.th.min_ocr_confidence: why.append(f"OCR confidence {blk.ocr_confidence:.0f}")
        return make_finding(rule, "NEEDS_REVIEW", 0.55, "FSSAI licence number is hard to read; cannot verify it.",
                            f"The number is {', '.join(why)}. We cannot say it is wrong, only that we cannot read it reliably.",
                            expected=exp, observed="Unreadable / uncertain", block=blk, fix="Print the licence number darker and sharper, then re-check.")
    num = ocr_num or llm_num
    if num == approved:
        return make_finding(rule, "PASS", 0.95, "FSSAI licence number is legible and matches approved info.", "14 digits read and compared.",
                            expected=exp, observed=num, block=blk)
    if len(num or "") != digits_n:
        return make_finding(rule, "FAIL", 0.85, f"Licence number has {len(num or '')} digits; {digits_n} required.", "A licence number must have exactly 14 digits.",
                            expected=exp, observed=num or "?", block=blk, fix="Correct the licence number.")
    return make_finding(rule, "FAIL", 0.93, "Licence number differs from the approved licence.", "The printed number does not equal the approved number.",
                        expected=exp, observed=num, block=blk, fix=f"Print {approved}.")


# ---------------------------------------------------------------- consistency pass
def consistency_findings(ctx: CheckContext) -> list[Finding]:
    """Same value appearing in several places on the pack must agree (front/back/side)."""
    rule = Rule(id="R-CON-01", title="Values repeated on the pack must agree", text="Net quantity, MRP and product name printed in several places must be identical.",
                category="data_consistency", severity="major", check_type="deterministic_match", source="PackGuard built-in consistency pass")
    out = []
    qty = [(b, parse_quantity(b.text)) for b in ctx.art.text_blocks if re.search(r"net\s*(qty|quantity|wt|weight)", b.text, re.I)]
    qty = [(b, to_base_units(*q)) for b, q in qty if q]
    if len({q for _, q in qty}) > 1:
        a, c = qty[0][0], qty[1][0]
        out.append(make_finding(rule, "FAIL", 0.9, "Net quantity differs between two places on the pack.",
                                f"'{a.text}' and '{c.text}' disagree.", expected="identical values", observed=f"{a.text} | {c.text}", block=a,
                                fix="Make every net quantity identical."))
    names = [b for b in ctx.blocks("product_name")]
    if len({norm(b.text) for b in names}) > 1:
        out.append(make_finding(rule, "NEEDS_REVIEW", 0.6, "Product name appears with different spellings.",
                                "Check each occurrence.", expected="identical", observed=" | ".join(b.text for b in names), block=names[0]))
    return out
