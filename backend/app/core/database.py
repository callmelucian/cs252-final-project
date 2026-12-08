import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

# Base Directory: cs252-final-project/backend
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Automatically load environment variables from backend/.env or root .env
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")
load_dotenv()

def _resolve_storage_path(env_var: str, default_subpath: str) -> Path:
    raw = os.getenv(env_var)
    if not raw:
        return (BASE_DIR / default_subpath).resolve()
    p = Path(raw)
    if p.is_absolute():
        return p
    # If the relative path explicitly starts with "backend", resolve from project root
    parts = p.parts
    if parts and parts[0] == "backend":
        return (BASE_DIR.parent / p).resolve()
    # Otherwise, always anchor relative paths to BASE_DIR (backend/)
    return (BASE_DIR / p).resolve()


# Storage Paths (strictly anchored within backend/ unless an explicit absolute path is provided)
DATA_DIR = _resolve_storage_path("DATA_DIR", "data")
UPLOADS_DIR = _resolve_storage_path("UPLOADS_DIR", "uploads")
KEYFRAMES_DIR = _resolve_storage_path("KEYFRAMES_DIR", "keyframes")
INDICES_DIR = _resolve_storage_path("INDICES_DIR", "indices")
METADATA_DIR = _resolve_storage_path("METADATA_DIR", "data/metadata")
LOGS_DIR = _resolve_storage_path("LOGS_DIR", "data/logs")

# Ensure runtime directories exist
for directory in [DATA_DIR, UPLOADS_DIR, KEYFRAMES_DIR, INDICES_DIR, METADATA_DIR, LOGS_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# SQLite Database URL
DB_PATH = DATA_DIR / "lecture_nav.db"
raw_db_url = os.getenv("DATABASE_URL")
if not raw_db_url:
    DATABASE_URL = f"sqlite:///{DB_PATH}"
elif raw_db_url.startswith("sqlite:///") and not raw_db_url.startswith("sqlite:////") and ":\\" not in raw_db_url:
    rel_sqlite_path = raw_db_url.replace("sqlite:///", "", 1)
    p_db = Path(rel_sqlite_path)
    if not p_db.is_absolute():
        if p_db.parts and p_db.parts[0] == "backend":
            resolved_db = (BASE_DIR.parent / p_db).resolve()
        else:
            resolved_db = (BASE_DIR / p_db).resolve()
        DATABASE_URL = f"sqlite:///{resolved_db.as_posix()}"
    else:
        DATABASE_URL = raw_db_url
else:
    DATABASE_URL = raw_db_url

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)

# Enable foreign keys and SQLite performance pragmas
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    # Ingestion now writes progress and partial indices while requests read and write:
    # wait for a lock instead of failing at once with "database is locked".
    cursor.execute("PRAGMA busy_timeout=5000")
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
    except Exception:
        cursor.execute("PRAGMA journal_mode=DELETE")
    cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def run_schema_migrations(target_engine):
    """
    Lightweight, non-destructive SQLite migration.
    Inspects existing database columns and applies missing columns if table already exists.
    """
    with target_engine.connect() as conn:
        dbapi_conn = conn.connection
        cursor = dbapi_conn.cursor()
        
        # Check tables existence
        tables = {row[0] for row in cursor.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()}
        
        if "videos" in tables:
            v_cols = {row[1] for row in cursor.execute("PRAGMA table_info(videos);").fetchall()}
            if "frame_count" not in v_cols:
                cursor.execute("ALTER TABLE videos ADD COLUMN frame_count INTEGER DEFAULT 0;")
            if "file_size_bytes" not in v_cols:
                cursor.execute("ALTER TABLE videos ADD COLUMN file_size_bytes INTEGER DEFAULT 0;")
            # Progressive indexing columns. Videos indexed before them are fully indexed.
            if "index_version" not in v_cols:
                cursor.execute("ALTER TABLE videos ADD COLUMN index_version INTEGER DEFAULT 0;")
            if "ocr_slides_indexed" not in v_cols:
                cursor.execute("ALTER TABLE videos ADD COLUMN ocr_slides_indexed INTEGER DEFAULT 0;")
                cursor.execute("UPDATE videos SET ocr_slides_indexed = slide_count WHERE status = 'ready';")
            if "indexed_modalities" not in v_cols:
                cursor.execute("ALTER TABLE videos ADD COLUMN indexed_modalities TEXT DEFAULT '[]';")
                cursor.execute(
                    "UPDATE videos SET indexed_modalities = '[\"visual\", \"asr\", \"ocr\"]' WHERE status = 'ready';"
                )
            if "owner_id" not in v_cols:
                cursor.execute("ALTER TABLE videos ADD COLUMN owner_id VARCHAR(64);")
            cursor.execute("CREATE INDEX IF NOT EXISTS ix_videos_owner_id ON videos(owner_id);")

        if "corpora" in tables:
            c_cols = {row[1] for row in cursor.execute("PRAGMA table_info(corpora);").fetchall()}
            if "owner_id" not in c_cols:
                cursor.execute("ALTER TABLE corpora ADD COLUMN owner_id VARCHAR(64);")
            cursor.execute("CREATE INDEX IF NOT EXISTS ix_corpora_owner_id ON corpora(owner_id);")

        if "notebooks" in tables:
            n_cols = {row[1] for row in cursor.execute("PRAGMA table_info(notebooks);").fetchall()}
            if "owner_id" not in n_cols:
                cursor.execute("ALTER TABLE notebooks ADD COLUMN owner_id VARCHAR(64);")
            cursor.execute("CREATE INDEX IF NOT EXISTS ix_notebooks_owner_id ON notebooks(owner_id);")
                
        if "jobs" in tables:
            j_cols = {row[1] for row in cursor.execute("PRAGMA table_info(jobs);").fetchall()}
            if "effort" not in j_cols:
                cursor.execute("ALTER TABLE jobs ADD COLUMN effort VARCHAR(16);")

        if "segments" in tables:
            s_cols = {row[1] for row in cursor.execute("PRAGMA table_info(segments);").fetchall()}
            if "ocr_json" not in s_cols:
                cursor.execute("ALTER TABLE segments ADD COLUMN ocr_json TEXT DEFAULT '[]';")
            if "asr_words_json" not in s_cols:
                cursor.execute("ALTER TABLE segments ADD COLUMN asr_words_json TEXT DEFAULT '[]';")

        dbapi_conn.commit()
        cursor.close()

# Run migrations on default engine
run_schema_migrations(engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
