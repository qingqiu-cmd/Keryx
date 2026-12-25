import os
import tempfile

# Force deterministic offline mode for the test suite before importing the app.
os.environ["KERYX_PROVIDER"] = "offline"
os.environ["KERYX_DB_PATH"] = os.path.join(
    tempfile.mkdtemp(prefix="keryx-tests-"), "history.db"
)
os.environ.pop("KERYX_LLM_API_KEY", None)
os.environ.pop("OPENAI_API_KEY", None)

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def client():
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client

# Keep unit tests fast and independent of the local ONNX model download.
os.environ.setdefault("KERYX_EMBEDDING_ENABLED", "false")
