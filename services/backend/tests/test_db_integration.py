"""
Real PostgreSQL integration tests against configured development database.
Executed only when a valid PostgreSQL connection is available.
Tests transaction rollback, schema presence, and constraint enforcement.
"""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db.session import get_database_url, get_sessionmaker
from app.models.device import AppDevice, UserPreference

# Only run if a valid PostgreSQL DATABASE_URL is available
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        get_database_url() is None,
        reason="Live PostgreSQL database is not configured in environment.",
    ),
]


@pytest.fixture(scope="module")
def db_session():
    """Provides a transactional database session rolled back after each test."""
    sm = get_sessionmaker()
    session = sm()
    yield session
    session.rollback()
    session.close()


def test_live_postgres_connection_and_identity(db_session):
    """Verify live PostgreSQL connectivity and version."""
    result = db_session.execute(text("SELECT 1")).scalar()
    assert result == 1

    info = db_session.execute(text("SELECT current_database(), current_user, version()")).fetchone()
    assert info is not None
    assert info[0] == "postgres"
    assert "PostgreSQL" in info[2]


def test_live_schema_all_six_tables_exist(db_session):
    """Verify that all six TalkBridge tables exist in the live database."""
    tables_query = text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
    rows = db_session.execute(tables_query).fetchall()
    table_names = {r[0] for r in rows}
    expected_tables = {
        "alembic_version",
        "app_devices",
        "device_push_tokens",
        "user_preferences",
        "call_sessions",
        "call_events",
        "call_invitations",
        "webhook_events",
    }
    assert expected_tables.issubset(table_names)


def test_live_alembic_version_is_head(db_session):
    """Verify that the live database version matches Alembic revision 003_dual_call_invitations."""
    version = db_session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version == "003_dual_call_invitations"


def test_live_rls_enabled_on_all_tables(db_session):
    """Verify that Row Level Security is active on all seven public tables."""
    rls_query = text(
        "SELECT relname, relrowsecurity FROM pg_class "
        "JOIN pg_namespace ON pg_namespace.oid = pg_class.relnamespace "
        "WHERE pg_namespace.nspname = 'public' "
        "AND relname IN ('app_devices', 'device_push_tokens', 'user_preferences', 'call_sessions', 'call_events', 'call_invitations', 'webhook_events')"
    )
    rows = db_session.execute(rls_query).fetchall()
    assert len(rows) == 7
    for row in rows:
        assert row[1] is True, f"RLS is not enabled on table {row[0]}"


def test_live_status_check_constraint_enforced(db_session):
    """Verify that PostgreSQL check constraint rejects invalid device status."""
    device = AppDevice(
        installation_id=f"test-inst-{uuid.uuid4().hex[:8]}",
        status="invalid_status",
    )
    db_session.add(device)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_live_language_pair_constraint_enforced(db_session):
    """Verify that PostgreSQL check constraint rejects identical source/target languages."""
    device = AppDevice(
        installation_id=f"test-inst-{uuid.uuid4().hex[:8]}",
        status="active",
    )
    db_session.add(device)
    db_session.flush()

    # Identical language pair (ta-IN == ta-IN) must violate check_user_pref_languages_differ
    pref = UserPreference(
        device_id=device.id,
        my_language="ta-IN",
        other_language="ta-IN",
    )
    db_session.add(pref)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
