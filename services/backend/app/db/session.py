"""
Database engine and session management.
Supports PostgreSQL via psycopg 3 with synchronous connection pooling.
"""

import logging
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger("talkbridge.db")

_engine: Engine | None = None
_SessionLocal: sessionmaker | None = None


def get_database_url() -> str | None:
    """
    Retrieves and normalizes the database connection URL.
    Ensures postgresql+psycopg dialect is used for PostgreSQL connections.
    """
    settings = get_settings()
    url = settings.DATABASE_URL
    if not url:
        return None

    # Handle common prefixes
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql://") and not url.startswith("postgresql+"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)

    # Validate that it is a supported database URI
    if not url.startswith("postgresql"):
        logger.warning(
            "DATABASE_URL is set but does not use a PostgreSQL scheme (found scheme: %s).", url.split(":")[0]
        )
        return None

    return url


def get_engine() -> Engine | None:
    """
    Initializes and returns the SQLAlchemy engine singleton.
    Returns None if DATABASE_URL is not configured or invalid.
    """
    global _engine
    if _engine is not None:
        return _engine

    url = get_database_url()
    if not url or not url.startswith("postgresql"):
        return None

    try:
        _engine = create_engine(
            url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
        )
        return _engine
    except Exception as exc:
        logger.warning("Could not initialize database engine: %s", exc)
        return None


def get_sessionmaker() -> sessionmaker | None:
    """Returns the sessionmaker singleton bound to the database engine."""
    global _SessionLocal
    if _SessionLocal is not None:
        return _SessionLocal

    engine = get_engine()
    if engine is None:
        return None

    _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return _SessionLocal


def get_db() -> Generator[Session | None, None, None]:
    """
    FastAPI dependency yielding a database session.
    Yields None if database is not configured.
    """
    sm = get_sessionmaker()
    if sm is None:
        yield None
        return

    session: Session = sm()
    try:
        yield session
    finally:
        session.close()
