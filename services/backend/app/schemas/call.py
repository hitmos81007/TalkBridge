"""
Call session and media room metadata schemas.
Maintains two-room isolation and strictly forbids audio/transcript persistence.
"""

import re
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.preferences import SupportedLanguage

E164_REGEX = re.compile(r"^\+[1-9]\d{6,14}$")

CallType = Literal["internet", "regular_number"]
CallDirection = Literal["outgoing", "incoming"]
WorkerStatus = Literal["idle", "starting", "ready", "failed", "stopped"]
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

TERMINAL_CALL_STATUSES: frozenset[str] = frozenset({"ended", "failed", "expired"})
ACTIVE_CALL_STATUSES: frozenset[str] = frozenset(
    {"created", "ringing", "waiting_for_app", "connecting", "active", "ending"}
)


class CallSessionCreate(BaseModel):
    """Payload to initiate an outgoing telephone call with translation."""

    destination_e164: str = Field(description="Target mobile phone number in E.164 format (+91...)")
    my_language: SupportedLanguage = Field(default="ta-IN", description="Mobile user language")
    other_language: SupportedLanguage = Field(default="te-IN", description="Telephone participant language")
    idempotency_key: str | None = Field(
        default=None,
        min_length=4,
        max_length=128,
        description="Optional client idempotency key to prevent duplicate billable SIP attempts",
    )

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
    device_id: uuid.UUID = Field(description="Initiating/owning device ID")
    call_type: CallType = Field(default="regular_number", description="Transport mode: internet or regular_number")
    peer_device_id: uuid.UUID | None = Field(default=None, description="Recipient device ID for internet calls")
    direction: CallDirection = Field(description="Call direction (outgoing / incoming)")
    status: CallStatus = Field(description="Current call lifecycle status")
    mode: TranslationMode = Field(description="Audio mode: passthrough or translated")
    my_language: SupportedLanguage = Field(description="Mobile user language")
    other_language: SupportedLanguage = Field(description="Peer / PSTN participant language")
    caller_e164: str | None = Field(default=None, description="Caller phone number (masked if private)")
    callee_e164: str | None = Field(default=None, description="Callee phone number (regular_number mode)")
    did_e164: str | None = Field(default=None, description="DID assigned to PSTN leg")
    app_room_name: str = Field(description="Private LiveKit app-side room (tb-call-{call_id}-app)")
    pstn_room_name: str | None = Field(
        default=None, description="Private LiveKit PSTN-side room (tb-call-{call_id}-pstn)"
    )
    peer_room_name: str | None = Field(
        default=None, description="Private LiveKit internet peer room (tb-call-{call_id}-peer)"
    )
    sip_participant_identity: str | None = Field(default=None, description="SIP participant identity in PSTN room")
    provider_call_id: str | None = Field(default=None, description="Provider/SIP call identifier")
    caller_webrtc_connected_at: datetime | None = Field(default=None, description="Caller WebRTC join timestamp")
    peer_webrtc_connected_at: datetime | None = Field(default=None, description="Peer WebRTC join timestamp")
    peer_consent_confirmed_at: datetime | None = Field(default=None, description="Peer AI consent timestamp")
    worker_status: WorkerStatus = Field(default="idle", description="Authoritative interpreter worker lifecycle state")
    translation_enabled_at: datetime | None = Field(default=None, description="Timestamp translation was enabled")
    consent_notice_at: datetime | None = Field(default=None, description="Timestamp audible notice played")
    started_at: datetime | None = Field(default=None, description="Call start timestamp")
    answered_at: datetime | None = Field(default=None, description="Call answer timestamp")
    ended_at: datetime | None = Field(default=None, description="Call end timestamp")
    end_reason: str | None = Field(default=None, description="Sanitized termination reason")
    created_at: datetime = Field(description="Creation timestamp")

    @field_validator("call_type", mode="before")
    @classmethod
    def _default_call_type(cls, v: Any) -> str:
        return v or "regular_number"

    @field_validator("worker_status", mode="before")
    @classmethod
    def _default_worker_status(cls, v: Any) -> str:
        return v or "idle"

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


class CallOutgoingResponse(BaseModel):
    """Response for initiating an outgoing PSTN call session."""

    session: CallSessionResponse
    app_room_token: CallTokenResponse | None = Field(
        default=None,
        description="Present when SIP origination started; None if session failed immediately",
    )
    idempotent_replay: bool = Field(
        default=False,
        description="True when an existing session was returned for a repeated idempotency key",
    )


class CallActionResponse(BaseModel):
    """Response for accept/decline/mode/end call operations."""

    session: CallSessionResponse
    app_room_token: CallTokenResponse | None = None


class CallModeUpdateRequest(BaseModel):
    """
    Request to switch between passthrough and translated mode.
    NOTE: Client-supplied worker_ready / consent_notice_played are deprecated and IGNORED
    as authoritative proof; backend verifies worker runtime state and consent independently.
    """

    mode: TranslationMode
    consent_notice_played: bool | None = Field(
        default=None,
        deprecated=True,
        description="Deprecated/ignored client hint; backend requires server-tracked disclosure + positive consent",
    )
    worker_ready: bool | None = Field(
        default=None,
        deprecated=True,
        description="Deprecated/ignored client hint; backend verifies authenticated worker readiness",
    )


class CallEndRequest(BaseModel):
    """Optional termination reason when ending a call."""

    reason: str = Field(default="user_hangup", min_length=1, max_length=64)
