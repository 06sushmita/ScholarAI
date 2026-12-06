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


def _raise_local_mongod_file_limit():
    """The local dev mongod starts with a 1024 open-files soft limit; the suite creates many isolated test DBs
    (~100 files each), which made mongod abort (WiredTiger 'Too many open files') and leave journal files behind.
    Raise the soft limit of the LOCAL test mongod only (no-op when it is absent, remote or already high)."""
    import subprocess
    try:
        pids = subprocess.run(["pgrep", "-x", "mongod"], capture_output=True, text=True, timeout=5).stdout.split()
        for pid in pids:
            limits = Path(f"/proc/{pid}/limits").read_text()
            soft = next((line.split()[3] for line in limits.splitlines() if line.startswith("Max open files")), "0")
            if soft.isdigit() and int(soft) < 65536:
                subprocess.run(["prlimit", "--pid", pid, "--nofile=65536:1048576"], capture_output=True, timeout=5)
    except Exception:  # never block the test run
        pass


def pytest_configure(config):
    config.addinivalue_line("markers", "live: performs a real network/LLM call")
    _raise_local_mongod_file_limit()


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
