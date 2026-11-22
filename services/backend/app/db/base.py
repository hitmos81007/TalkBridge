"""
Database declarative base and metadata registry.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """
    SQLAlchemy DeclarativeBase for TalkBridge.
    All models inherit from this base class.
    """

    pass
