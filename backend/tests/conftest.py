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

from fastapi.testclient import TestClient
from main import app
from app.pipeline.orchestrator import default_orchestrator, PipelineOrchestrator
from app.core.database import engine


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

    # Reset global default_orchestrator instance to default mock stages
    fresh_mock = PipelineOrchestrator()
    default_orchestrator.segmenter = fresh_mock.segmenter
    default_orchestrator.asr = fresh_mock.asr
    default_orchestrator.ocr = fresh_mock.ocr
    default_orchestrator.figures = fresh_mock.figures
    default_orchestrator.embedder = fresh_mock.embedder
    default_orchestrator.verifier = fresh_mock.verifier


@pytest.fixture
def client():
    return TestClient(app)
