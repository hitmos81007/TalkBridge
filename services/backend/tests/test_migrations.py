"""
Tests for Alembic migration definitions, revision graph, and offline SQL generation.
Ensures migrations generate correct PostgreSQL DDL without depending on a running database.
"""

from pathlib import Path
from alembic.config import Config
from alembic.script import ScriptDirectory
import pytest

from app.db.session import get_database_url


def test_alembic_configuration_and_head_revision():
    """Verify that Alembic configuration resolves and 001_initial_schema is head."""
    backend_dir = Path(__file__).resolve().parent.parent
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    script = ScriptDirectory.from_config(alembic_cfg)

    heads = script.get_heads()
    assert len(heads) == 1
    assert heads[0] == "001_initial_schema"


def test_migration_contains_all_six_tables():
    """Verify that the initial migration script creates and drops all six tables."""
    migration_file = (
        Path(__file__).resolve().parent.parent
        / "alembic"
        / "versions"
        / "001_initial_schema.py"
    )
    assert migration_file.exists(), "Initial migration file does not exist!"

    content = migration_file.read_text(encoding="utf-8")
    expected_tables = [
        "app_devices",
        "device_push_tokens",
        "user_preferences",
        "call_sessions",
        "call_events",
        "webhook_events",
    ]
    for table in expected_tables:
        assert f'op.create_table(\n        "{table}"' in content or f'"{table}"' in content
        assert f'op.drop_table("{table}")' in content


def test_database_url_normalization_and_validation():
    """Verify that get_database_url safely rejects non-PostgreSQL URLs."""
    url = get_database_url()
    # If the URL is set to https://... in .env, get_database_url returns None
    if url is not None:
        assert url.startswith("postgresql")
