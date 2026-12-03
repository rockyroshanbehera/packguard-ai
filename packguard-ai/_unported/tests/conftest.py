import json
import pytest
from packguard import config
from packguard.llm_client import LLMClient
from packguard.rulebook import load_curated, rules_for_regime


@pytest.fixture(scope="session")
def approved():
    return json.loads((config.SAMPLES_DIR / "approved_product_info.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def rules():
    return rules_for_regime(load_curated(), "IN")


@pytest.fixture(scope="session")
def demo_llm():
    return LLMClient(None)
