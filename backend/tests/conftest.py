import os
import secrets
import tempfile
import uuid

# Tests must never inherit the developer's demo or production database from
# backend/.env. Respect an explicitly supplied test DATABASE_URL, otherwise
# give this test process its own SQLite file outside the repository.
_test_database = os.path.join(tempfile.gettempdir(), f"courtly-pytest-{uuid.uuid4().hex}.sqlite")
os.environ.setdefault("DATABASE_URL", "sqlite:///" + _test_database.replace("\\", "/"))
# The local backend may opt into Ollama for demonstrations. TestClient tests
# must stay deterministic and offline unless a test explicitly injects a client.
os.environ["LLM_PROVIDER"] = "mock"
# The deployed backend may run the dedicated 7B criterion evaluator
# (EVALUATOR_MODE=criterion_7b in backend/.env). The general TestClient suite
# uses the deterministic mock LLM, whose responses follow the legacy scoring
# contract, so pin legacy mode here (overriding any value loaded from .env) to
# keep the suite isolated from the live evaluator deployment. Tests that need
# another mode build Settings(...) directly.
os.environ["EVALUATOR_MODE"] = "legacy"
# Test events must not enter the real security audit log.
os.environ["SECURITY_AUDIT_LOG_PATH"] = os.path.join(tempfile.gettempdir(), f"courtly-pytest-audit-{uuid.uuid4().hex}.log")

import pytest

# Keep the test app isolated from a developer's local .env while satisfying
# the runtime's requirement for a non-default JWT signing key.
os.environ.setdefault("JWT_SECRET", secrets.token_hex(32))

from app.core.rate_limit import clear_all_rate_limits


@pytest.fixture(autouse=True)
def reset_rate_limits_fixture():
    clear_all_rate_limits()
    yield
    clear_all_rate_limits()
