import os
import shutil
import tempfile
from pathlib import Path
import pytest

# 1. Create an isolated temporary test storage root BEFORE any app modules are imported
_TEST_STORAGE_ROOT = Path(tempfile.mkdtemp(prefix="lecture_nav_pytest_"))

# Set storage environment variables so app.core.database binds exclusively to this temp folder
os.environ["DATA_DIR"] = str(_TEST_STORAGE_ROOT / "data")
os.environ["UPLOADS_DIR"] = str(_TEST_STORAGE_ROOT / "uploads")
os.environ["KEYFRAMES_DIR"] = str(_TEST_STORAGE_ROOT / "keyframes")
os.environ["INDICES_DIR"] = str(_TEST_STORAGE_ROOT / "indices")
os.environ["METADATA_DIR"] = str(_TEST_STORAGE_ROOT / "data" / "metadata")
os.environ["LOGS_DIR"] = str(_TEST_STORAGE_ROOT / "data" / "logs")
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_STORAGE_ROOT / 'data' / 'test_lecture_nav.db').as_posix()}"

# Ensure automated test suite runs in isolated mock mode regardless of local .env flags
for stage_flag in [
    "USE_REAL_SEGMENTER",
    "USE_REAL_ASR",
    "USE_REAL_OCR",
    "USE_REAL_EMBEDDER",
    "USE_REAL_VERIFIER",
]:
    os.environ[stage_flag] = "0"

# Empty (not unset) so the local .env cannot fill them in: tests never use a real cloud key.
for key_name in ["GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY", "CLAUDE_MODEL"]:
    os.environ[key_name] = ""

# Deterministic auth test configuration
TEST_ADMIN_USERNAME = "admin"
TEST_ADMIN_PASSWORD = "test-admin-pass-123"
os.environ["ADMIN_USERNAME"] = TEST_ADMIN_USERNAME
os.environ["ADMIN_PASSWORD"] = TEST_ADMIN_PASSWORD
os.environ["ALLOW_REGISTRATION"] = "1"
os.environ["ALLOW_USER_UPLOADS"] = "1"

from fastapi.testclient import TestClient
from main import app
from app.core.security import login_rate_limiter
from app.pipeline.orchestrator import default_orchestrator, PipelineOrchestrator
from app.core.database import engine


def authenticate_test_client(
    test_client: TestClient,
    username: str = TEST_ADMIN_USERNAME,
    password: str = TEST_ADMIN_PASSWORD,
) -> TestClient:
    res = test_client.post(
        "/api/v1/auth/login",
        json={"identifier": username, "password": password, "remember_session": True},
    )
    assert res.status_code == 200, f"Test authentication failed for {username}: {res.text}"
    return test_client


@pytest.fixture(scope="session", autouse=True)
def clean_test_storage():
    """
    Session-level autouse fixture:
    Ensures all generated test data (uploads, keyframes, FAISS indices,
    metadata JSONs, SQLite database, logs) is stored in a sandboxed temp directory
    and automatically purged after the test suite finishes.
    """
    yield
    # Dispose SQLAlchemy engine to release open file locks on Windows
    engine.dispose()
    # Delete the temporary directory and all contents
    shutil.rmtree(_TEST_STORAGE_ROOT, ignore_errors=True)


@pytest.fixture(autouse=True)
def isolate_test_environment(monkeypatch):
    """Enforce mock pipeline stages and reset default orchestrator across all tests."""
    monkeypatch.setenv("USE_REAL_SEGMENTER", "0")
    monkeypatch.setenv("USE_REAL_ASR", "0")
    monkeypatch.setenv("USE_REAL_OCR", "0")
    monkeypatch.setenv("USE_REAL_EMBEDDER", "0")
    monkeypatch.setenv("USE_REAL_VERIFIER", "0")

    # Reset global default_orchestrator instance to default mock stages and clear rate limits
    login_rate_limiter.reset_all()
    fresh_mock = PipelineOrchestrator()
    default_orchestrator.segmenter = fresh_mock.segmenter
    default_orchestrator.asr = fresh_mock.asr
    default_orchestrator.ocr = fresh_mock.ocr
    default_orchestrator.figures = fresh_mock.figures
    default_orchestrator.embedder = fresh_mock.embedder
    default_orchestrator.verifier = fresh_mock.verifier


@pytest.fixture
def client():
    return authenticate_test_client(TestClient(app))


@pytest.fixture
def anon_client():
    return TestClient(app)


@pytest.fixture
def make_user_client():
    def _factory(
        username: str,
        password: str = "user-pass-123",
        display_name: str | None = None,
        role: str = "user",
    ) -> TestClient:
        if role == "admin":
            admin_c = authenticate_test_client(TestClient(app))
            res = admin_c.post(
                "/api/v1/users",
                json={
                    "username": username,
                    "password": password,
                    "display_name": display_name,
                    "role": "admin",
                },
            )
            assert res.status_code in (201, 409), res.text
            c = TestClient(app)
            return authenticate_test_client(c, username=username, password=password)

        c = TestClient(app)
        res = c.post(
            "/api/v1/auth/register",
            json={
                "username": username,
                "password": password,
                "display_name": display_name,
                "remember_session": True,
            },
        )
        if res.status_code == 409:
            return authenticate_test_client(c, username=username, password=password)
        assert res.status_code == 201, res.text
        return c

    return _factory
