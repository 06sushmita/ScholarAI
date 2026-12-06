import os
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from config import load_settings  # noqa: E402

BASE_ENV = {
    "MONGO_URL": "mongodb://localhost:27017",
    "DB_NAME": "msea_phase0_tests",
    "CORS_ORIGINS": "http://localhost:3000",
    "EMERGENT_LLM_KEY": "sk-emergent-testkey123456",
    "LLM_PROVIDER": "anthropic",
    "LLM_MODEL": "claude-sonnet-5-5",
}


def pytest_configure(config):
    config.addinivalue_line("markers", "live: performs a real network/LLM call")


@pytest.fixture
def make_settings():
    def _make(**overrides):
        env = {**BASE_ENV, **overrides}
        return load_settings({k: v for k, v in env.items() if v is not None})
    return _make


@pytest.fixture
def real_settings():
    return load_settings(os.environ)


from tests.phase1_helpers import app_client, phase1_settings  # noqa: E402,F401
