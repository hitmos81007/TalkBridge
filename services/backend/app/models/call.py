"""
Call session and call event database models.
Strictly implements Document 05 specifications.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.device import AppDevice
    from app.models.webhook import WebhookEvent


class CallSession(Base):
    """
    Canonical call session linking mobile participant and PSTN participant.
    Maintains isolation across tb-{call_id}-app and tb-{call_id}-pstn rooms.
    """

    __tablename__ = "call_sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("app_devices.id"),
        nullable=False,
        index=True,
    )
    direction: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="created",
        server_default=text("'created'"),
    )
    mode: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="passthrough",
        server_default=text("'passthrough'"),
    )
    my_language: Mapped[str] = mapped_column(String, nullable=False)
    other_language: Mapped[str] = mapped_column(String, nullable=False)

    caller_e164: Mapped[str | None] = mapped_column(String, nullable=True)
    callee_e164: Mapped[str] = mapped_column(String, nullable=False)
    did_e164: Mapped[str | None] = mapped_column(String, nullable=True)

    app_room_name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    pstn_room_name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    sip_participant_identity: Mapped[str | None] = mapped_column(String, nullable=True)
    provider_call_id: Mapped[str | None] = mapped_column(String, nullable=True)

    translation_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consent_notice_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_reason: Mapped[str | None] = mapped_column(String, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # Relationships
    device: Mapped["AppDevice"] = relationship("AppDevice", back_populates="call_sessions")
    events: Mapped[list["CallEvent"]] = relationship(
        "CallEvent",
        back_populates="call_session",
        cascade="all, delete-orphan",
    )
    webhook_events: Mapped[list["WebhookEvent"]] = relationship(
        "WebhookEvent",
        back_populates="call_session",
    )

    __table_args__ = (
        CheckConstraint(
            "direction IN ('outgoing', 'incoming')",
            name="check_call_session_direction",
        ),
        CheckConstraint(
            "status IN ('created', 'ringing', 'waiting_for_app', 'connecting', 'active', 'ending', 'ended', 'failed', 'expired')",
            name="check_call_session_status",
        ),
        CheckConstraint(
            "mode IN ('passthrough', 'translated')",
            name="check_call_session_mode",
        ),
        CheckConstraint(
            "my_language IN ('ta-IN', 'te-IN')",
            name="check_call_session_my_language",
        ),
        CheckConstraint(
            "other_language IN ('ta-IN', 'te-IN')",
            name="check_call_session_other_language",
        ),
        CheckConstraint(
            "my_language != other_language",
            name="check_call_session_languages_differ",
        ),
        Index("idx_call_sessions_device_created", "device_id", text("created_at DESC")),
        Index("idx_call_sessions_status_created", "status", "created_at"),
        Index(
            "idx_call_sessions_provider_call_id",
            "provider_call_id",
            unique=True,
            postgresql_where=text("provider_call_id IS NOT NULL"),
        ),
    )


class CallEvent(Base):
    """
    Audit-safe technical call events.
    Strictly forbids storing conversational audio or transcript text in metadata.
    """

    __tablename__ = "call_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    call_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("call_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String, nullable=False, index=True)
    event_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # Relationships
    call_session: Mapped["CallSession"] = relationship("CallSession", back_populates="events")
