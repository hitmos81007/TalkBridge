"""Add dual calling modes (internet & regular_number), shareable invite codes, and call_invitations.

Revision ID: 003_dual_call_invitations
Revises: 002_enable_rls
Create Date: 2026-11-26

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "003_dual_call_invitations"
down_revision: Union[str, None] = "002_enable_rls"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add shareable rotatable invite_code to app_devices (nullable during backfill, unique indexed)
    op.add_column("app_devices", sa.Column("invite_code", sa.String(length=24), nullable=True))
    op.execute(
        """
        UPDATE app_devices
        SET invite_code = 'TB-' || upper(substr(md5(id::text || ':' || installation_id), 1, 4))
            || '-' || upper(substr(md5(installation_id || ':' || id::text), 1, 4))
        WHERE invite_code IS NULL
        """
    )
    op.create_index("ix_app_devices_invite_code", "app_devices", ["invite_code"], unique=True)

    # 2. Extend call_sessions additively for dual transport modes ('internet' vs 'regular_number')
    op.alter_column("call_sessions", "callee_e164", existing_type=sa.String(), nullable=True)
    op.alter_column("call_sessions", "pstn_room_name", existing_type=sa.String(), nullable=True)

    op.add_column(
        "call_sessions",
        sa.Column(
            "call_type",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'regular_number'"),
        ),
    )
    op.add_column(
        "call_sessions",
        sa.Column("peer_device_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "call_sessions",
        sa.Column("peer_room_name", sa.String(), nullable=True),
    )
    op.add_column(
        "call_sessions",
        sa.Column("caller_webrtc_connected_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "call_sessions",
        sa.Column("peer_webrtc_connected_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "call_sessions",
        sa.Column("peer_consent_confirmed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "call_sessions",
        sa.Column(
            "worker_status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'idle'"),
        ),
    )

    op.create_foreign_key(
        "fk_call_sessions_peer_device_id",
        "call_sessions",
        "app_devices",
        ["peer_device_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_unique_constraint("uq_call_sessions_peer_room_name", "call_sessions", ["peer_room_name"])
    op.create_index("ix_call_sessions_peer_device_id", "call_sessions", ["peer_device_id"], unique=False)
    op.create_check_constraint(
        "check_call_session_call_type",
        "call_sessions",
        "call_type IN ('internet', 'regular_number')",
    )
    op.create_check_constraint(
        "check_call_session_worker_status",
        "call_sessions",
        "worker_status IN ('idle', 'starting', 'ready', 'failed', 'stopped')",
    )

    # 3. Create call_invitations table for expiring one-time Mode A invitations
    op.create_table(
        "call_invitations",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("call_session_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("caller_device_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recipient_device_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("caller_display_name", sa.String(length=64), nullable=True),
        sa.Column("caller_my_language", sa.String(length=16), nullable=False),
        sa.Column("caller_other_language", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["call_session_id"], ["call_sessions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["caller_device_id"], ["app_devices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["recipient_device_id"], ["app_devices.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("call_session_id"),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'declined', 'cancelled', 'expired')",
            name="check_call_invitation_status",
        ),
        sa.CheckConstraint(
            "caller_my_language IN ('ta-IN', 'te-IN')",
            name="check_call_invitation_caller_my_language",
        ),
        sa.CheckConstraint(
            "caller_other_language IN ('ta-IN', 'te-IN')",
            name="check_call_invitation_caller_other_language",
        ),
        sa.CheckConstraint(
            "caller_my_language != caller_other_language",
            name="check_call_invitation_languages_differ",
        ),
        sa.CheckConstraint(
            "caller_device_id != recipient_device_id",
            name="check_call_invitation_no_self_call",
        ),
    )
    op.create_index("ix_call_invitations_caller_device_id", "call_invitations", ["caller_device_id"], unique=False)
    op.create_index(
        "ix_call_invitations_recipient_device_id", "call_invitations", ["recipient_device_id"], unique=False
    )
    op.create_index(
        "idx_call_invitations_recipient_status",
        "call_invitations",
        ["recipient_device_id", "status", "expires_at"],
        unique=False,
    )
    op.create_index(
        "uq_call_invitations_caller_idempotency",
        "call_invitations",
        ["caller_device_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    # 4. Enforce Supabase RLS parity on the new call_invitations table
    op.execute("ALTER TABLE call_invitations ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.execute("ALTER TABLE call_invitations DISABLE ROW LEVEL SECURITY")
    op.drop_index("uq_call_invitations_caller_idempotency", table_name="call_invitations")
    op.drop_index("idx_call_invitations_recipient_status", table_name="call_invitations")
    op.drop_index("ix_call_invitations_recipient_device_id", table_name="call_invitations")
    op.drop_index("ix_call_invitations_caller_device_id", table_name="call_invitations")
    op.drop_table("call_invitations")

    op.drop_constraint("check_call_session_worker_status", "call_sessions", type_="check")
    op.drop_constraint("check_call_session_call_type", "call_sessions", type_="check")
    op.drop_index("ix_call_sessions_peer_device_id", table_name="call_sessions")
    op.drop_constraint("uq_call_sessions_peer_room_name", "call_sessions", type_="unique")
    op.drop_constraint("fk_call_sessions_peer_device_id", "call_sessions", type_="foreignkey")
    op.drop_column("call_sessions", "worker_status")
    op.drop_column("call_sessions", "peer_consent_confirmed_at")
    op.drop_column("call_sessions", "peer_webrtc_connected_at")
    op.drop_column("call_sessions", "caller_webrtc_connected_at")
    op.drop_column("call_sessions", "peer_room_name")
    op.drop_column("call_sessions", "peer_device_id")
    op.drop_column("call_sessions", "call_type")

    op.drop_index("ix_app_devices_invite_code", table_name="app_devices")
    op.drop_column("app_devices", "invite_code")
