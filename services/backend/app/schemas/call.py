"""
Call session and media room metadata schemas.
Maintains two-room isolation and strictly forbids audio/transcript persistence.
"""

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.preferences import SupportedLanguage

E164_REGEX = re.compile(r"^\+[1-9]\d{6,14}$")

CallDirection = Literal["outgoing", "incoming"]
CallStatus = Literal[
    "created",
    "ringing",
    "waiting_for_app",
    "connecting",
    "active",
    "ending",
    "ended",
    "failed",
    "expired",
]
TranslationMode = Literal["passthrough", "translated"]


class CallSessionCreate(BaseModel):
    """Payload to initiate an outgoing telephone call with translation."""

    destination_e164: str = Field(description="Target mobile phone number in E.164 format (+91...)")
    my_language: SupportedLanguage = Field(default="ta-IN", description="Mobile user language")
    other_language: SupportedLanguage = Field(default="te-IN", description="Telephone participant language")

    @field_validator("destination_e164")
    @classmethod
    def validate_destination(cls, v: str) -> str:
        if not E164_REGEX.match(v):
            raise ValueError(f"Destination number '{v}' must be in standard E.164 format (e.g., +919876543210)")
        return v

    @model_validator(mode="after")
    def validate_languages_differ(self) -> "CallSessionCreate":
        if self.my_language == self.other_language:
            raise ValueError(
                f"my_language ({self.my_language}) and other_language ({self.other_language}) "
                "must be different for real-time translation."
            )
        return self


class CallSessionResponse(BaseModel):
    """Public call session metadata response (no secrets, audio or transcript)."""

    id: uuid.UUID = Field(description="Canonical call ID")
    device_id: uuid.UUID = Field(description="Owning device ID")
    direction: CallDirection = Field(description="Call direction (outgoing / incoming)")
    status: CallStatus = Field(description="Current call lifecycle status")
    mode: TranslationMode = Field(description="Audio mode: passthrough or translated")
    my_language: SupportedLanguage = Field(description="Mobile user language")
    other_language: SupportedLanguage = Field(description="PSTN participant language")
    caller_e164: str | None = Field(default=None, description="Caller phone number (masked if private)")
    callee_e164: str = Field(description="Callee phone number")
    did_e164: str | None = Field(default=None, description="DID assigned to PSTN leg")
    app_room_name: str = Field(description="Private LiveKit app-side room (tb-{call_id}-app)")
    pstn_room_name: str = Field(description="Private LiveKit PSTN-side room (tb-{call_id}-pstn)")
    translation_enabled_at: datetime | None = Field(default=None, description="Timestamp translation was enabled")
    consent_notice_at: datetime | None = Field(default=None, description="Timestamp audible notice played")
    started_at: datetime | None = Field(default=None, description="Call start timestamp")
    answered_at: datetime | None = Field(default=None, description="Call answer timestamp")
    ended_at: datetime | None = Field(default=None, description="Call end timestamp")
    end_reason: str | None = Field(default=None, description="Sanitized termination reason")
    created_at: datetime = Field(description="Creation timestamp")

    model_config = {"from_attributes": True}


class CallTokenRequest(BaseModel):
    """Request payload to retrieve a short-lived LiveKit room token for a call."""

    call_session_id: uuid.UUID = Field(description="Canonical CallSession UUID")


class CallTokenResponse(BaseModel):
    """Authenticated LiveKit connection parameters. Strictly scoped to the App room."""

    server_url: str = Field(description="LiveKit WebSocket server URL (wss://...)")
    room_name: str = Field(description="Isolated mobile application room name (ends with -app)")
    token: str = Field(description="Short-lived least-privilege JWT token")
    expires_in: int = Field(default=900, description="Token expiration window in seconds")
