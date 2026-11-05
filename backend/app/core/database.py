import os
from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

# Base Directory: cs252-final-project/backend
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Storage Paths
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
UPLOADS_DIR = Path(os.getenv("UPLOADS_DIR", BASE_DIR / "uploads"))
KEYFRAMES_DIR = Path(os.getenv("KEYFRAMES_DIR", BASE_DIR / "keyframes"))
INDICES_DIR = Path(os.getenv("INDICES_DIR", BASE_DIR / "indices"))

# Ensure runtime directories exist
for directory in [DATA_DIR, UPLOADS_DIR, KEYFRAMES_DIR, INDICES_DIR]:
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

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
