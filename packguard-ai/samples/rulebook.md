# GreenLeaf Foods Packaging Compliance Rulebook v1.2 (Demo)

> Simplified, illustrative rules for demonstration; derived from the general structure of FSSAI labelling requirements; not legal advice.

Each rule has a stable ID. Severity: critical (blocks release), major (blocks release), minor (advisory).

## §2 Net quantity
- **R-QTY-01 · Net quantity on front panel** — Net quantity must be present on the front panel, in metric units (g/kg/ml/L). *(critical)*
- **R-QTY-02 · Net quantity matches approved info** — Net quantity must match the approved product information exactly. *(critical)*

## §3 Typography
- **R-TYP-01 · Net quantity text height >= 2.0 mm** — Net quantity text height must be at least 2.0 mm. *(major)*
- **R-TYP-02 · Mandatory information text height >= 1.5 mm** — Mandatory information (ingredients, allergen, manufacturer) must have a minimum text height of 1.5 mm. *(major)*

## §4 Mandatory information
- **R-ING-01 · Ingredient list present** — An ingredient list must be present on the pack. *(major)*
- **R-ALG-01 · Allergen declaration** — An allergen declaration ("Contains: ...") is required whenever the ingredient list includes a known allergen (peanuts, tree nuts, milk, soy, wheat, etc.). *(critical)*
- **R-MFR-01 · Manufacturer name and address** — Manufacturer name and address must be present. *(major)*
- **R-DTE-01 · Best before / Use by statement** — A "Best before" or "Use by" statement must be present. *(major)*

## §5 Logos and licence
- **R-LOG-01 · Veg mark near product name** — A vegetarian green-dot mark must be shown for vegetarian products near the product name. *(major)*
- **R-LOG-02 · FSSAI logo present** — The FSSAI logo must be present on the pack. *(major)*
- **R-LOG-03 · FSSAI licence number (14 digits)** — A 14-digit FSSAI licence number must be present, legible, and match the approved licence. *(major)*

## §6 Brand colour
- **R-COL-01 · Brand colour #E4572E (DeltaE <= 6)** — Brand name must use brand color #E4572E (tolerance Delta E <= 6). *(major)*

## §7 Marketing claims
- **R-MKT-01 · No unsubstantiated claims** — Claims like "100% natural", "healthiest", "best", "cures", "pure" are not permitted without documented substantiation. *(critical)*
- **R-MKT-02 · Nutrient/health claims need data** — Nutrient or health-related claims ("good source of...") require supporting nutrition data on the pack. Flag for human review if unclear. *(minor)*

## §8 Data consistency
- **R-DAT-01 · MRP matches approved info** — MRP printed anywhere must match approved info and be consistent across panels. *(critical)*
- **R-DAT-02 · Product name matches** — Product name must match the approved name exactly. *(major)*

## §9 Legibility
- **R-LEG-01 · Legibility: contrast >= 4.5:1** — Text/background contrast ratio must be >= 4.5:1 for mandatory information; otherwise flag for human review. *(minor)*

## Regulatory references
The demo rules above are simplified and do not quote exact legal thresholds from these documents.
- FDA Food Labeling Guide: https://www.fda.gov/regulatory-information/search-fda-guidance-documents/guidance-industry-food-labeling-guide
- FSSAI Packaging & Labelling Regulations: https://www.fssai.gov.in/upload/uploadfiles/files/Packaging_Labelling_Regulations.pdf
