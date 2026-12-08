"""Unit tests for security primitives, legacy SQLite schema migration, and auth bootstrap."""
import sqlite3
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, run_schema_migrations
from app.core.security import (
    LoginRateLimiter,
    derive_display_name,
    derive_initials,
    generate_bootstrap_password,
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.models.db_models import CorpusModel, NotebookModel, UserModel, VideoModel
from app.services.auth_service import bootstrap_auth


def test_scrypt_hash_and_verify():
    pw = "s3cur3-Lectur3-Pass!"
    h1 = hash_password(pw)
    h2 = hash_password(pw)
    assert h1.startswith("scrypt$")
    assert h1 != h2  # unique random salt per hash
    assert verify_password(pw, h1) is True
    assert verify_password("wrong-pass", h1) is False
    assert verify_password(pw, "malformed-hash") is False
    assert verify_password("", h1) is False


def test_session_token_sha256_and_bootstrap_password():
    raw, digest = generate_session_token()
    assert raw != digest
    assert len(digest) == 64
    assert hash_session_token(raw) == digest

    boot_pw = generate_bootstrap_password()
    assert len(boot_pw) == 16


def test_username_and_initials_derivation():
    assert derive_display_name("alice.chen@cs.edu") == "Alice Chen"
    assert derive_initials("Alice Chen") == "AC"
    assert derive_initials("admin") == "AD"


def test_login_rate_limiter_sliding_window():
    limiter = LoginRateLimiter(max_attempts=3, window_seconds=60.0)
    key = ("127.0.0.1", "alice")
    assert limiter.check_allowed(key) is True
    limiter.record_failure(key)
    limiter.record_failure(key)
    assert limiter.check_allowed(key) is True
    limiter.record_failure(key)
    assert limiter.check_allowed(key) is False
    limiter.clear(key)
    assert limiter.check_allowed(key) is True


def test_legacy_migration_assigns_existing_content_to_admin(tmp_path, monkeypatch):
    """Pre-auth SQLite databases migrate cleanly: existing videos/corpora/notebooks are assigned to admin."""
    db_file = tmp_path / "legacy.db"
    raw = sqlite3.connect(db_file)
    raw.executescript(
        """
        CREATE TABLE corpora (
            id VARCHAR(64) PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            description TEXT,
            created_at DATETIME
        );
        CREATE TABLE videos (
            id VARCHAR(64) PRIMARY KEY,
            corpus_id VARCHAR(64),
            title VARCHAR(255) NOT NULL,
            filename VARCHAR(255) NOT NULL,
            file_path VARCHAR(512) NOT NULL,
            duration FLOAT DEFAULT 0.0,
            resolution VARCHAR(32) DEFAULT '1920x1080',
            fps FLOAT DEFAULT 30.0,
            frame_count INTEGER DEFAULT 0,
            file_size_bytes INTEGER DEFAULT 0,
            status VARCHAR(32) DEFAULT 'ready',
            slide_count INTEGER DEFAULT 0,
            index_version INTEGER DEFAULT 0,
            indexed_modalities TEXT DEFAULT '[]',
            ocr_slides_indexed INTEGER DEFAULT 0,
            created_at DATETIME,
            updated_at DATETIME
        );
        CREATE TABLE notebooks (
            id VARCHAR(64) PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            description TEXT,
            created_at DATETIME,
            updated_at DATETIME,
            study_note_markdown TEXT,
            study_note_engine VARCHAR(64),
            study_note_ai_generated BOOLEAN DEFAULT 0,
            study_note_generated_at DATETIME,
            study_note_item_count INTEGER DEFAULT 0
        );
        INSERT INTO corpora (id, name) VALUES ('corp_legacy', 'LIN101');
        INSERT INTO videos (id, corpus_id, title, filename, file_path, status)
        VALUES ('vid_legacy', 'corp_legacy', 'Typology 1', 'vid_legacy.mp4', 'vid_legacy.mp4', 'ready');
        INSERT INTO notebooks (id, name) VALUES ('nb_legacy', 'Review Notes');
        """
    )
    raw.commit()
    raw.close()

    eng = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
    try:
        Base.metadata.create_all(bind=eng)
        run_schema_migrations(eng)

        SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=eng)
        monkeypatch.setenv("ADMIN_USERNAME", "rootadmin")
        monkeypatch.setenv("ADMIN_PASSWORD", "")
        generated_pw = bootstrap_auth(db_factory=SessionFactory)
        assert generated_pw is not None and len(generated_pw) == 16

        db = SessionFactory()
        try:
            admin = db.query(UserModel).filter(UserModel.username == "rootadmin").one()
            assert admin.role == "admin"
            assert verify_password(generated_pw, admin.password_hash)

            vid = db.query(VideoModel).filter(VideoModel.id == "vid_legacy").one()
            corp = db.query(CorpusModel).filter(CorpusModel.id == "corp_legacy").one()
            nb = db.query(NotebookModel).filter(NotebookModel.id == "nb_legacy").one()
            assert vid.owner_id == admin.id
            assert corp.owner_id == admin.id
            assert nb.owner_id == admin.id
        finally:
            db.close()
    finally:
        eng.dispose()
