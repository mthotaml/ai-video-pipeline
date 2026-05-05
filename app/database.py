"""
database.py — SQLite database setup using SQLAlchemy.
The database file (video_pipeline.db) is created automatically in the
project root when the app starts.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from .config import config

# check_same_thread=False is required for SQLite when used with FastAPI threads
engine = create_engine(
    config.DATABASE_URL,
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI dependency — yields a database session, closes it when done."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables. Called once at app startup."""
    from . import models  # noqa: F401 — registers models with Base
    Base.metadata.create_all(bind=engine)
