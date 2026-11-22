"""Initial schema for TalkBridge tables: app_devices, device_push_tokens, user_preferences, call_sessions, call_events, webhook_events.

Revision ID: 001_initial_schema
Revises:
Create Date: 2026-11-22

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. app_devices
    op.create_table(
        "app_devices",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("installation_id", sa.String(), nullable=False),
        sa.Column("phone_e164", sa.String(), nullable=True),
        sa.Column("assigned_did_e164", sa.String(), nullable=True),
        sa.Column("display_name", sa.String(), nullable=True),
        sa.Column("status", sa.String(), server_default=sa.text("'active'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.CheckConstraint("status IN ('active', 'disabled')", name="check_app_device_status"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("installation_id", name="uq_app_devices_installation_id"),
    )
    op.create_index("ix_app_devices_installation_id", "app_devices", ["installation_id"])

    # 2. device_push_tokens
    op.create_table(
        "device_push_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("device_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(), server_default=sa.text("'fcm'"), nullable=False),
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("token_ciphertext", sa.String(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("provider IN ('fcm')", name="check_device_push_token_provider"),
        sa.ForeignKeyConstraint(["device_id"], ["app_devices.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_device_push_tokens_device_id", "device_push_tokens", ["device_id"])
    op.create_index("ix_device_push_tokens_token_hash", "device_push_tokens", ["token_hash"])

    # 3. user_preferences
    op.create_table(
        "user_preferences",
        sa.Column("device_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("my_language", sa.String(), server_default=sa.text("'ta-IN'"), nullable=False),
        sa.Column("other_language", sa.String(), server_default=sa.text("'te-IN'"), nullable=False),
        sa.Column("region_hint", sa.String(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("my_language IN ('ta-IN', 'te-IN')", name="check_user_pref_my_language"),
        sa.CheckConstraint("other_language IN ('ta-IN', 'te-IN')", name="check_user_pref_other_language"),
        sa.CheckConstraint("my_language != other_language", name="check_user_pref_languages_differ"),
        sa.ForeignKeyConstraint(["device_id"], ["app_devices.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("device_id"),
    )

    # 4. call_sessions
    op.create_table(
        "call_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("device_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("direction", sa.String(), nullable=False),
        sa.Column("status", sa.String(), server_default=sa.text("'created'"), nullable=False),
        sa.Column("mode", sa.String(), server_default=sa.text("'passthrough'"), nullable=False),
        sa.Column("my_language", sa.String(), nullable=False),
        sa.Column("other_language", sa.String(), nullable=False),
        sa.Column("caller_e164", sa.String(), nullable=True),
        sa.Column("callee_e164", sa.String(), nullable=False),
        sa.Column("did_e164", sa.String(), nullable=True),
        sa.Column("app_room_name", sa.String(), nullable=False),
        sa.Column("pstn_room_name", sa.String(), nullable=False),
        sa.Column("sip_participant_identity", sa.String(), nullable=True),
        sa.Column("provider_call_id", sa.String(), nullable=True),
        sa.Column("translation_enabled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consent_notice_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_reason", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("direction IN ('outgoing', 'incoming')", name="check_call_session_direction"),
        sa.CheckConstraint("status IN ('created', 'ringing', 'waiting_for_app', 'connecting', 'active', 'ending', 'ended', 'failed', 'expired')", name="check_call_session_status"),
        sa.CheckConstraint("mode IN ('passthrough', 'translated')", name="check_call_session_mode"),
        sa.CheckConstraint("my_language IN ('ta-IN', 'te-IN')", name="check_call_session_my_language"),
        sa.CheckConstraint("other_language IN ('ta-IN', 'te-IN')", name="check_call_session_other_language"),
        sa.CheckConstraint("my_language != other_language", name="check_call_session_languages_differ"),
        sa.ForeignKeyConstraint(["device_id"], ["app_devices.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("app_room_name", name="uq_call_sessions_app_room_name"),
        sa.UniqueConstraint("pstn_room_name", name="uq_call_sessions_pstn_room_name"),
    )
    op.create_index("ix_call_sessions_device_id", "call_sessions", ["device_id"])
    op.create_index("idx_call_sessions_device_created", "call_sessions", ["device_id", sa.text("created_at DESC")])
    op.create_index("idx_call_sessions_status_created", "call_sessions", ["status", "created_at"])
    op.create_index(
        "idx_call_sessions_provider_call_id",
        "call_sessions",
        ["provider_call_id"],
        unique=True,
        postgresql_where=sa.text("provider_call_id IS NOT NULL"),
    )

    # 5. call_events
    op.create_table(
        "call_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("call_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["call_id"], ["call_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_call_events_call_id", "call_events", ["call_id"])
    op.create_index("ix_call_events_event_type", "call_events", ["event_type"])

    # 6. webhook_events
    op.create_table(
        "webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("external_event_id", sa.String(), nullable=True),
        sa.Column("call_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("payload_hash", sa.String(), nullable=False),
        sa.Column("status", sa.String(), server_default=sa.text("'received'"), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("provider IN ('exotel', 'livekit')", name="check_webhook_event_provider"),
        sa.CheckConstraint("status IN ('received', 'processed', 'failed', 'ignored')", name="check_webhook_event_status"),
        sa.ForeignKeyConstraint(["call_id"], ["call_sessions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_webhook_events_call_id", "webhook_events", ["call_id"])
    op.create_index("ix_webhook_events_payload_hash", "webhook_events", ["payload_hash"])
    op.create_index(
        "uq_webhook_events_provider_external_id",
        "webhook_events",
        ["provider", "external_event_id"],
        unique=True,
        postgresql_where=sa.text("external_event_id IS NOT NULL"),
    )

    # Enable Row Level Security (RLS) on all public tables to protect data from public PostgREST API access
    for table in [
        "app_devices",
        "device_push_tokens",
        "user_preferences",
        "call_sessions",
        "call_events",
        "webhook_events",
    ]:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("webhook_events")
    op.drop_table("call_events")
    op.drop_table("call_sessions")
    op.drop_table("user_preferences")
    op.drop_table("device_push_tokens")
    op.drop_table("app_devices")
