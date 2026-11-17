"""
Unit tests for centralized backend logging and process monitoring.
"""
import logging
from pathlib import Path
import pytest
from app.core.logging_config import setup_logging, DEFAULT_LOG_FORMAT


def test_setup_logging_configuration(tmp_path, monkeypatch):
    test_log_file = "test_backend.log"
    monkeypatch.setenv("LOGS_DIR", str(tmp_path))

    # Re-initialize logging with DEBUG level
    app_logger = setup_logging(log_level="DEBUG", log_to_file=True, log_file_name=test_log_file)

    assert app_logger.name == "app"
    root_logger = logging.getLogger()
    assert root_logger.level == logging.DEBUG

    # Check handlers
    handler_types = [type(h).__name__ for h in root_logger.handlers]
    assert "StreamHandler" in handler_types
    assert "RotatingFileHandler" in handler_types

    # Write a test log
    app_logger.info("Monitoring test message: pipeline stage running")

    # Verify log written to disk
    log_file = tmp_path / test_log_file
    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "Monitoring test message: pipeline stage running" in content
    assert "INFO" in content
    assert "app" in content


def test_http_request_monitoring_middleware(client, caplog):
    caplog.set_level(logging.INFO)
    response = client.get("/api/v1/health")
    assert response.status_code == 200

    # Verify incoming and outgoing request logs
    records = [r.message for r in caplog.records]
    has_incoming = any("--> GET /api/v1/health" in m for m in records)
    has_outgoing = any("<-- GET /api/v1/health 200" in m for m in records)

    assert has_incoming, f"Expected incoming request log, got: {records}"
    assert has_outgoing, f"Expected outgoing response log with latency, got: {records}"
