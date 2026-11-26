"""
Unit tests for SQLAlchemy models, metadata constraints, and privacy architecture.
Strictly verifies compliance with Document 05 without mocking PostgreSQL types with SQLite.
"""

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.db.base import Base
from app.models.call import CallEvent, CallInvitation, CallSession
from app.models.device import AppDevice, DevicePushToken, UserPreference
from app.models.webhook import WebhookEvent


def test_all_six_models_registered_in_metadata():
    """Verify that all six Document 05 tables plus CallInvitation are registered on Base.metadata."""
    table_names = set(Base.metadata.tables.keys())
    expected_tables = {
        "app_devices",
        "device_push_tokens",
        "user_preferences",
        "call_sessions",
        "call_events",
        "call_invitations",
        "webhook_events",
    }
    assert expected_tables.issubset(table_names)


def test_strict_privacy_no_audio_or_transcript_tables():
    """
    Step 4 & 7 Privacy requirement:
    Verify that NO tables for raw audio, transcripts, or recordings exist.
    """
    table_names = set(Base.metadata.tables.keys())
    forbidden_terms = {"transcript", "audio", "recording", "utterance_text", "conversation"}
    for table in table_names:
        for term in forbidden_terms:
            assert term not in table.lower(), f"Forbidden table '{table}' found in database schema!"


def test_app_devices_model_schema():
    """Verify app_devices columns, types, and constraints."""
    table = AppDevice.__table__
    assert isinstance(table.c.id.type, UUID)
    assert table.c.id.primary_key is True
    assert table.c.installation_id.nullable is False
    assert table.c.status.nullable is False

    # Check constraint
    check_names = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
    assert "check_app_device_status" in check_names

    # Unique constraint on installation_id
    uq_columns = []
    for c in table.constraints:
        if isinstance(c, UniqueConstraint):
            uq_columns.extend([col.name for col in c.columns])
    assert "installation_id" in uq_columns or any(
        idx.unique for idx in table.indexes if "installation_id" in idx.columns
    )


def test_device_push_tokens_model_schema():
    """Verify device_push_tokens columns, foreign key, and provider constraint."""
    table = DevicePushToken.__table__
    assert isinstance(table.c.id.type, UUID)
    assert isinstance(table.c.device_id.type, UUID)

    # FK cascade delete to app_devices.id
    fks = list(table.foreign_keys)
    assert len(fks) == 1
    fk = fks[0]
    assert fk.column.table.name == "app_devices"
    assert fk.ondelete == "CASCADE"

    # Provider constraint
    check_names = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
    assert "check_device_push_token_provider" in check_names


def test_user_preferences_model_schema_and_language_constraints():
    """Verify user_preferences language pairs, constraints, and cascade delete."""
    table = UserPreference.__table__
    assert table.c.device_id.primary_key is True

    # FK cascade delete to app_devices.id
    fks = list(table.foreign_keys)
    assert len(fks) == 1
    fk = fks[0]
    assert fk.column.table.name == "app_devices"
    assert fk.ondelete == "CASCADE"

    # Check constraints on language pair
    check_names = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
    assert "check_user_pref_my_language" in check_names
    assert "check_user_pref_other_language" in check_names
    assert "check_user_pref_languages_differ" in check_names


def test_call_sessions_model_schema_and_room_isolation():
    """Verify call_sessions columns, room uniqueness, and constraints."""
    table = CallSession.__table__
    assert isinstance(table.c.id.type, UUID)
    assert table.c.app_room_name.unique is True or any(
        isinstance(c, UniqueConstraint) and "app_room_name" in [col.name for col in c.columns]
        for c in table.constraints
    )
    assert table.c.pstn_room_name.unique is True or any(
        isinstance(c, UniqueConstraint) and "pstn_room_name" in [col.name for col in c.columns]
        for c in table.constraints
    )

    check_names = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
    assert "check_call_session_call_type" in check_names
    assert "check_call_session_worker_status" in check_names
    assert "check_call_session_direction" in check_names
    assert "check_call_session_status" in check_names
    assert "check_call_session_mode" in check_names
    assert "check_call_session_my_language" in check_names
    assert "check_call_session_other_language" in check_names
    assert "check_call_session_languages_differ" in check_names

    index_names = {idx.name for idx in table.indexes}
    assert "idx_call_sessions_device_created" in index_names
    assert "idx_call_sessions_status_created" in index_names
    assert "idx_call_sessions_provider_call_id" in index_names


def test_call_invitations_model_schema():
    """Verify call_invitations security constraints (no self-call, valid status, cascade)."""
    table = CallInvitation.__table__
    assert isinstance(table.c.id.type, UUID)
    check_names = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
    assert "check_call_invitation_status" in check_names
    assert "check_call_invitation_languages_differ" in check_names
    assert "check_call_invitation_no_self_call" in check_names
    index_names = {idx.name for idx in table.indexes}
    assert "idx_call_invitations_recipient_status" in index_names
    assert "uq_call_invitations_caller_idempotency" in index_names


def test_call_events_model_schema():
    """Verify call_events JSONB metadata and foreign key cascade."""
    table = CallEvent.__table__
    assert isinstance(table.c.id.type, UUID)
    assert isinstance(table.c.metadata.type, JSONB)

    fks = list(table.foreign_keys)
    assert len(fks) == 1
    assert fks[0].column.table.name == "call_sessions"
    assert fks[0].ondelete == "CASCADE"


def test_webhook_events_model_schema_and_idempotency_index():
    """Verify webhook_events status constraints and partial unique idempotency index."""
    table = WebhookEvent.__table__
    assert isinstance(table.c.id.type, UUID)

    fks = list(table.foreign_keys)
    assert len(fks) == 1
    assert fks[0].column.table.name == "call_sessions"
    assert fks[0].ondelete == "SET NULL"

    check_names = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
    assert "check_webhook_event_provider" in check_names
    assert "check_webhook_event_status" in check_names

    index_names = {idx.name for idx in table.indexes}
    assert "uq_webhook_events_provider_external_id" in index_names
