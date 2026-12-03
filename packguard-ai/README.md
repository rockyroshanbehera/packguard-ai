# PackGuard AI
AI-assisted packaging artwork compliance checker (Esko / IFSCO hackathon prototype).

## Quick start
```
pip install -r requirements.txt && make generate-samples && streamlit run app.py
make test      # pytest, no API key needed
make evaluate  # recall / false-alarm numbers -> samples/evaluation.json
```
## Design
- **Code for facts:** quantity/MRP/name equality, font mm (`px/dpi*25.4`, an approximation), CIELAB dE, WCAG contrast, presence checks.
- **LLM for judgment:** fuzzy claim rules. Demo mode reads cached outputs in `samples/cached/`.
- **Three states + grounding:** a FAIL needs confidence >= 0.80 and evidence matched to OCR text (rapidfuzz >= 85), otherwise it becomes NEEDS_REVIEW with a visible reason.
- **Human in the loop:** Accept / Dismiss / Escalate per finding, included in the JSON export.

## Status of this build
Done: schemas, deterministic checks, grounding, engine, Streamlit UI, rule-based chat, tests, evaluation.
Not yet: live OCR (pytesseract), live vision-LLM extraction and judgment (`llm_client`), rulebook parsing/embeddings, PDF ingest, HTML export, real artwork images, architecture docs.
Demo rules are simplified and illustrative, not legal advice.
