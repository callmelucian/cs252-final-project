"""
Centralized logging configuration for CS252 Lecture Navigation Backend.
Provides structured formatting, level configuration, and dual console/file handlers.
"""
import logging
import logging.handlers
import os
from pathlib import Path
import sys
from typing import Optional

from app.core.database import LOGS_DIR, BASE_DIR

DEFAULT_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
DEFAULT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging(
    log_level: Optional[str] = None,
    log_to_file: bool = True,
    log_file_name: str = "backend.log",
    log_dir: Optional[Path] = None,
) -> logging.Logger:
    """
    Initializes root and application loggers.
    Log level is read from the LOG_LEVEL environment variable or defaults to INFO.
    """
    level_name = log_level or os.getenv("LOG_LEVEL", "INFO").upper()
    numeric_level = getattr(logging, level_name, logging.INFO)

    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    # Avoid duplicate handlers on re-initialization
    if root_logger.hasHandlers():
        root_logger.handlers.clear()

    formatter = logging.Formatter(DEFAULT_LOG_FORMAT, datefmt=DEFAULT_DATE_FORMAT)

    # Console Handler (stdout)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # Rotating File Handler
    env_logs_dir = os.getenv("LOGS_DIR")
    if env_logs_dir:
        p = Path(env_logs_dir)
        target_dir = log_dir or (p if p.is_absolute() else (BASE_DIR / p).resolve())
    else:
        target_dir = log_dir or LOGS_DIR
    if log_to_file:
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
            log_file_path = target_dir / log_file_name
            file_handler = logging.handlers.RotatingFileHandler(
                str(log_file_path),
                maxBytes=10 * 1024 * 1024,  # 10 MB per file
                backupCount=5,
                encoding="utf-8",
            )
            file_handler.setLevel(numeric_level)
            file_handler.setFormatter(formatter)
            root_logger.addHandler(file_handler)
        except Exception as exc:
            root_logger.warning(f"Failed to initialize rotating file logger: {exc}")

    # Silence excessively verbose external loggers
    for noisy in ["urllib3", "sentence_transformers", "transformers", "ppocr", "passlib", "multipart"]:
        logging.getLogger(noisy).setLevel(logging.WARNING)

    app_logger = logging.getLogger("app")
    app_logger.info(f"Backend logging initialized at level {level_name}. Log path: {target_dir / log_file_name}")
    return app_logger
