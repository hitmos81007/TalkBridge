"""
Pydantic schemas for Mode A (Internet Call) invitations, dual-party WebRTC connection tracking,
role-scoped room tokens, and dual consent confirmation.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.call import CallSessionResponse, CallTokenResponse, TranslationMode
from app.schemas.preferences import SupportedLanguage

InvitationStatus = Literal["pending", "accepted", "declined", "cancelled", "expired"]


class InternetCallInviteCreate(BaseModel):
    """Request payload to invite another TalkBridge user via their shareable invite code."""

    recipient_invite_code: str = Field(
        min_length=5,
        max_length=24,
        description="Recipient's rotatable shareable TalkBridge invite code (e.g., TB-XXXX-XXXX)",
    )
    my_language: SupportedLanguage = Field(default="ta-IN", description="Caller spoken language")
    other_language: SupportedLanguage = Field(default="te-IN", description="Recipient spoken language")
    expires_in_seconds: int = Field(
        default=60,
        ge=15,
        le=180,
        description="Invitation validity timeout before automatic expiry",
    )
    idempotency_key: str | None = Field(
        default=None,
        min_length=4,
        max_length=128,
        description="Client idempotency key preventing duplicate concurrent invitations",
    )

    @model_validator(mode="after")
    def validate_languages_differ(self) -> InternetCallInviteCreate:
        if self.my_language == self.other_language:
            raise ValueError(f"my_language ({self.my_language}) and other_language ({self.other_language}) must differ")
        return self


class CallInvitationResponse(BaseModel):
    """Public invitation metadata (never leaks installation_id or bearer credentials)."""

    id: uuid.UUID
    call_session_id: uuid.UUID | None = None
    caller_device_id: uuid.UUID
    recipient_device_id: uuid.UUID
    caller_display_name: str | None = None
    caller_my_language: SupportedLanguage
    caller_other_language: SupportedLanguage
    status: InvitationStatus
    direction_for_viewer: Literal["outgoing", "incoming"] = "incoming"
    expires_at: datetime
    responded_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class InternetCallInviteResponse(BaseModel):
    """Response for creating or replaying an outgoing Internet Call invitation."""

    invitation: CallInvitationResponse
    session: CallSessionResponse
    app_room_token: CallTokenResponse | None = None
    idempotent_replay: bool = False


class PendingInvitationsResponse(BaseModel):
    """Incoming and outgoing pending invitations plus optional active internet call session."""

    incoming: list[CallInvitationResponse] = Field(default_factory=list)
    outgoing: list[CallInvitationResponse] = Field(default_factory=list)
    active_session: CallSessionResponse | None = None


class InternetCallAcceptResponse(BaseModel):
    """Response returned when the intended recipient accepts an invitation."""

    invitation: CallInvitationResponse
    session: CallSessionResponse
    peer_room_token: CallTokenResponse


class InternetCallActionResponse(BaseModel):
    """Generic invitation or call action response."""

    invitation: CallInvitationResponse | None = None
    session: CallSessionResponse


class InternetConsentRequest(BaseModel):
    """Explicit participant AI translation consent submission."""

    consented: bool = Field(description="True confirms user saw and accepted AI translation consent disclosure")


class InternetConsentResponse(BaseModel):
    """Combined dual-party consent status for Mode A Internet Calls."""

    session: CallSessionResponse
    caller_consented: bool
    peer_consented: bool
    both_consented: bool


class InternetModeUpdateRequest(BaseModel):
    """Request to toggle passthrough vs translated mode on an active Internet Call."""

    mode: TranslationMode


class WorkerStatusUpdateRequest(BaseModel):
    """Authoritative worker readiness, health heartbeat, and PSTN consent callback payload."""

    worker_status: Literal["starting", "ready", "failed", "stopped"]
    pstn_consent_played: bool = False
    control_url: str | None = Field(default=None, max_length=256)
    pid: int | None = Field(default=None, ge=1)
    audio_mode: TranslationMode | None = None
    translation_ready: bool = False
    reason: str | None = Field(default=None, max_length=64)
