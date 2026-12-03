from streamlit.testing.v1 import AppTest


def test_app_runs_demo_flow():
    at = AppTest.from_file("app.py", default_timeout=180).run()
    assert not at.exception
    for label in ("Use sample (with errors)", "Use sample rulebook", "Use sample product info"):
        next(b for b in at.button if b.label == label).click(); at.run()
    next(b for b in at.button if "Run compliance" in b.label).click(); at.run()
    assert not at.exception
    assert any("NOT READY" in m.value for m in at.markdown)
