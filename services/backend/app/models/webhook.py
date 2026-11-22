"""
Webhook event database model for provider idempotency.
Strictly implements Document 05 specifications.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.call import CallSession


class WebhookEvent(Base):
    """
    Tracks external webhook events from Exotel and LiveKit for idempotency.
    Never stores unredacted payloads, audio or conversational transcripts.
    """

    __tablename__ = "webhook_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    provider: Mapped[str] = mapped_column(String, nullable=False)
    external_event_id: Mapped[str | None] = mapped_column(String, nullable=True)
    call_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("call_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    payload_hash: Mapped[str] = mapped_column(String, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="received",
        server_default=text("'received'"),
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    call_session: Mapped[Optional["CallSession"]] = relationship(  # type: ignore[name-defined]
        "CallSession",
        back_populates="webhook_events",
    )

    __table_args__ = (
        CheckConstraint(
            "provider IN ('exotel', 'livekit')",
            name="check_webhook_event_provider",
        ),
        CheckConstraint(
            "status IN ('received', 'processed', 'failed', 'ignored')",
            name="check_webhook_event_status",
        ),
        Index(
            "uq_webhook_events_provider_external_id",
            "provider",
            "external_event_id",
            unique=True,
            postgresql_where=text("external_event_id IS NOT NULL"),
        ),
    )
