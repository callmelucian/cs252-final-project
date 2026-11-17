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

# Storage Paths
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
UPLOADS_DIR = Path(os.getenv("UPLOADS_DIR", BASE_DIR / "uploads"))
KEYFRAMES_DIR = Path(os.getenv("KEYFRAMES_DIR", BASE_DIR / "keyframes"))
INDICES_DIR = Path(os.getenv("INDICES_DIR", BASE_DIR / "indices"))
METADATA_DIR = Path(os.getenv("METADATA_DIR", DATA_DIR / "metadata"))
LOGS_DIR = Path(os.getenv("LOGS_DIR", DATA_DIR / "logs"))

# Ensure runtime directories exist
for directory in [DATA_DIR, UPLOADS_DIR, KEYFRAMES_DIR, INDICES_DIR, METADATA_DIR, LOGS_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# SQLite Database URL
DB_PATH = DATA_DIR / "lecture_nav.db"
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DB_PATH}")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)

# Enable foreign keys and SQLite performance pragmas
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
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
