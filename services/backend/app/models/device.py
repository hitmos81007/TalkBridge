"""
Device, push token, and user preference database models.
Strictly implements Document 05 specifications.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.call import CallSession


class AppDevice(Base):
    """
    Registered client application device.
    Uses random installation ID without hardware fingerprinting.
    """

    __tablename__ = "app_devices"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    installation_id: Mapped[str] = mapped_column(
        String,
        unique=True,
        nullable=False,
        index=True,
    )
    phone_e164: Mapped[str | None] = mapped_column(String, nullable=True)
    assigned_did_e164: Mapped[str | None] = mapped_column(String, nullable=True)
    display_name: Mapped[str | None] = mapped_column(String, nullable=True)
    invite_code: Mapped[str | None] = mapped_column(
        String(24),
        nullable=True,
        unique=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="active",
        server_default=text("'active'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relationships
    push_tokens: Mapped[list["DevicePushToken"]] = relationship(
        "DevicePushToken",
        back_populates="device",
        cascade="all, delete-orphan",
    )
    preferences: Mapped[Optional["UserPreference"]] = relationship(
        "UserPreference",
        back_populates="device",
        uselist=False,
        cascade="all, delete-orphan",
    )
    call_sessions: Mapped[list["CallSession"]] = relationship(
        "CallSession",
        back_populates="device",
        foreign_keys="CallSession.device_id",
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'disabled')",
            name="check_app_device_status",
        ),
    )


class DevicePushToken(Base):
    """
    Firebase Cloud Messaging push tokens bound to a device installation.
    Raw tokens are hashed for lookup; never logs or exposes plaintext tokens.
    """

    __tablename__ = "device_push_tokens"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("app_devices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="fcm",
        server_default=text("'fcm'"),
    )
    token_hash: Mapped[str] = mapped_column(String, nullable=False, index=True)
    token_ciphertext: Mapped[str | None] = mapped_column(String, nullable=True)
    active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relationships
    device: Mapped["AppDevice"] = relationship("AppDevice", back_populates="push_tokens")

    __table_args__ = (
        CheckConstraint(
            "provider IN ('fcm')",
            name="check_device_push_token_provider",
        ),
    )


class UserPreference(Base):
    """
    User language pair preferences.
    Tamil (ta-IN) and Telugu (te-IN) are supported in v1; languages must differ.
    """

    __tablename__ = "user_preferences"

    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("app_devices.id", ondelete="CASCADE"),
        primary_key=True,
    )
    my_language: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="ta-IN",
        server_default=text("'ta-IN'"),
    )
    other_language: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="te-IN",
        server_default=text("'te-IN'"),
    )
    region_hint: Mapped[str | None] = mapped_column(String, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relationships
    device: Mapped["AppDevice"] = relationship("AppDevice", back_populates="preferences")

    __table_args__ = (
        CheckConstraint(
            "my_language IN ('ta-IN', 'te-IN')",
            name="check_user_pref_my_language",
        ),
        CheckConstraint(
            "other_language IN ('ta-IN', 'te-IN')",
            name="check_user_pref_other_language",
        ),
        CheckConstraint(
            "my_language != other_language",
            name="check_user_pref_languages_differ",
        ),
    )
