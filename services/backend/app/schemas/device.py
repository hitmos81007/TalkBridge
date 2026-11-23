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
    status: Literal["active", "disabled"] = Field(description="Current device status")
    created_at: datetime = Field(description="Registration timestamp")
    last_seen_at: datetime | None = Field(default=None, description="Last activity timestamp")
    device_token: str | None = Field(default=None, description="Short-lived device credential for API authentication")

    model_config = {"from_attributes": True}
