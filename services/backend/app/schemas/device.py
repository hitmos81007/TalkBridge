"""
Device registration and profile schemas.
Uses random installation IDs without hardware fingerprinting.
"""

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

E164_REGEX = re.compile(r"^\+[1-9]\d{6,14}$")


class DeviceRegisterRequest(BaseModel):
    """Payload for client device registration."""

    installation_id: str = Field(
        min_length=8,
        max_length=128,
        description="Client-generated unique installation UUID; no hardware identifiers",
    )
    phone_e164: str | None = Field(
        default=None,
        description="Optional verified user phone number in E.164 format (+91...)",
    )
    display_name: str | None = Field(
        default=None,
        max_length=64,
        description="Optional user display label",
    )
    fcm_token: str | None = Field(
        default=None,
        max_length=512,
        description="Firebase Cloud Messaging device token for inbound call push",
    )

    @field_validator("phone_e164")
    @classmethod
    def validate_phone_e164(cls, v: str | None) -> str | None:
        if v is not None and not E164_REGEX.match(v):
            raise ValueError(f"Phone number '{v}' must be in standard E.164 format (e.g., +919876543210)")
        return v


class DeviceResponse(BaseModel):
    """Public device profile response."""

    id: uuid.UUID = Field(description="Canonical device UUID")
    installation_id: str = Field(description="Client installation UUID")
    phone_e164: str | None = Field(default=None, description="Contact phone in E.164 format")
    assigned_did_e164: str | None = Field(default=None, description="Assigned TalkBridge DID for inbound routing")
    display_name: str | None = Field(default=None, description="User display label")
    invite_code: str | None = Field(
        default=None,
        description="Private shareable code for Mode A Internet Calls (visible only to owning device)",
    )
    status: Literal["active", "disabled"] = Field(description="Current device status")
    created_at: datetime = Field(description="Registration timestamp")
    last_seen_at: datetime | None = Field(default=None, description="Last activity timestamp")
    device_token: str | None = Field(default=None, description="Short-lived device credential for API authentication")

    model_config = {"from_attributes": True}


class InviteCodeRotateResponse(BaseModel):
    """Response returned when an authenticated device rotates its shareable invite code."""

    device_id: uuid.UUID
    invite_code: str


class PushTokenRegisterRequest(BaseModel):
    """Payload for registering or refreshing a push notification token."""

    provider: Literal["fcm"] = Field(default="fcm", description="Push notification provider")
    token: str = Field(min_length=10, max_length=1024, description="Raw device registration push token")


class PushTokenResponse(BaseModel):
    """Sanitized push token registration response. Never exposes plaintext token."""

    device_id: uuid.UUID = Field(description="Associated device UUID")
    provider: str = Field(description="Push notification provider")
    token_hash: str = Field(description="SHA-256 hash of token for lookup")
    active: bool = Field(description="Whether push delivery to this token is active")
    updated_at: datetime = Field(description="Token registration timestamp")

    model_config = {"from_attributes": True}
