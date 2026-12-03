"""Generates rules, approved info, cached extractions and ground truth for the sample pack."""
import copy, json, pathlib
P = pathlib.Path(__file__).parent
def B(i, t, role, bb, h, oc=92, fg="#222222", bg="#FFF6E5"):
    return dict(id=i, text=t, role=role, bbox=bb, height_px=h, ocr_conf=oc, fg=fg, bg=bg)
ERR = dict(dpi=300, blocks=[
    B("b1", "Crunchy Munch", "brand", [.05, .09, .37, .09], 130, 96, "#C94A27"),
    B("b2", "Masala Peanuts", "product_name", [.05, .2, .3, .06], 70),
    B("b3", "Net Qty: 250 g", "net_quantity", [.69, .22, .14, .03], 14),
    B("b4", "MRP ₹60 (incl. all taxes)", "mrp", [.68, .11, .28, .05], 40),
    B("b5", "100% Natural & Healthiest Snack", "claim", [.05, .3, .47, .05], 36),
    B("b6", "Good source of energy", "claim", [.05, .37, .25, .04], 30),
    B("b7", "Ingredients: Peanuts (68%), Gram flour, Rice flour, Edible vegetable oil, Spices & condiments, Salt.", "ingredients", [.05, .51, .54, .07], 21),
    B("b8", "Mfd. by GreenLeaf Foods Pvt. Ltd., Plot 21, Industrial Estate, Pune 411019", "address", [.05, .68, .58, .04], 20),
    B("b9", "Best before 6 months from packaging", "best_before", [.05, .74, .38, .04], 22),
    B("b10", "Lic. No. 1234567890 1 4", "fssai_license", [.78, .78, .2, .04], 22, 41, "#cfc8bd", "#e9e5df")],
    fields=dict(product_name="Masala Peanuts", qty=250, unit="g", mrp=60, allergen_statement=None),
    logos=dict(veg_mark=[.42, .18, .04, .06], fssai_logo=[.68, .76, .09, .07]), colors=dict(brand="#C94A27"),
    llm={"R-MKT-01": dict(status="FAIL", confidence=.91, evidence="100% Natural & Healthiest Snack",
                          explanation="Absolute claims ('100% natural', 'healthiest') are banned without substantiation; approved_claims is empty.",
                          fix="Remove the claim or attach documented substantiation."),
         "R-MKT-02": dict(status="NEEDS_REVIEW", confidence=.6, evidence="Good source of energy",
                          explanation="A nutrition table exists, but the demo rulebook sets no threshold for this claim.",
                          fix="Confirm the energy value supports the claim, or remove it.")})
CLEAN = copy.deepcopy(ERR); bl = {b["id"]: b for b in CLEAN["blocks"]}
bl["b3"].update(text="Net Qty: 200 g", height_px=28); bl["b4"]["text"] = "MRP ₹55 (incl. all taxes)"; bl["b1"]["fg"] = "#E4572E"
bl["b5"]["text"] = "Crunchy, Roasted & Tasty"; bl["b10"].update(fg="#222222", bg="#FFF6E5", ocr_conf=90)
CLEAN["blocks"].append(B("b11", "Contains: Peanuts", "allergen", [.05, .6, .2, .03], 20))
CLEAN["fields"].update(qty=200, mrp=55, allergen_statement="Contains: Peanuts"); CLEAN["colors"]["brand"] = "#E4572E"
CLEAN["llm"]["R-MKT-01"] = dict(status="PASS", confidence=.9, evidence="Crunchy, Roasted & Tasty", explanation="No prohibited claims.", fix="")
R = lambda i, t, s, ty, **p: dict(id=i, title=t, severity=s, type=ty, params=p)
RULES = [R("R-QTY-01", "Net quantity on front panel", "critical", "present", role="net_quantity", label="Net quantity"),
    R("R-QTY-02", "Net quantity matches approved info", "critical", "compare", role="net_quantity", key="qty"),
    R("R-TYP-01", "Net quantity text >= 2.0 mm", "major", "font", role="net_quantity", min_mm=2.0),
    R("R-TYP-02", "Mandatory info text >= 1.5 mm", "major", "font", role="ingredients", min_mm=1.5),
    R("R-ALG-01", "Allergen declaration", "critical", "allergen"),
    R("R-LOG-01", "Veg mark shown", "major", "logo", name="veg_mark"),
    R("R-LOG-02", "FSSAI logo shown", "major", "logo", name="fssai_logo"),
    R("R-COL-01", "Brand colour #E4572E (dE <= 6)", "major", "color", hex="#E4572E", tol=6),
    R("R-MKT-01", "No unsubstantiated claims", "critical", "llm"),
    R("R-MKT-02", "Nutrient claims need data", "minor", "llm"),
    R("R-DAT-01", "MRP matches approved info", "critical", "compare", role="mrp", key="mrp"),
    R("R-DAT-02", "Product name matches", "major", "compare", role="product_name", key="name"),
    R("R-MFR-01", "Manufacturer name and address", "major", "present", role="address", label="Manufacturer address"),
    R("R-DTE-01", "Best-before statement", "major", "present", role="best_before", label="Best-before statement"),
    R("R-LEG-01", "Contrast >= 4.5:1", "minor", "legibility", roles=["ingredients", "address", "fssai_license", "best_before", "net_quantity"])]
APPROVED = dict(product_name="Masala Peanuts", net_quantity=dict(value=200, unit="g"), mrp=dict(value=55, currency="INR"),
    allergens=["peanuts"], fssai_license="12345678901234", brand_hex="#E4572E", approved_claims=[], country="IN", diet="vegetarian")
TRUTH = {"R-QTY-02": "FAIL", "R-ALG-01": "FAIL", "R-TYP-01": "FAIL", "R-COL-01": "FAIL", "R-MKT-01": "FAIL",
         "R-DAT-01": "FAIL", "R-LEG-01": "NEEDS_REVIEW", "R-MKT-02": "NEEDS_REVIEW"}
for n, o in {"rules.json": RULES, "approved_product_info.json": APPROVED, "ground_truth.json": TRUTH,
             "cached/extraction_errors.json": ERR, "cached/extraction_clean.json": CLEAN}.items():
    (P / n).write_text(json.dumps(o, indent=2, ensure_ascii=False), encoding="utf-8")
print("samples written")
