"""
Webhook ingestion schemas for LiveKit and Exotel telephony callbacks.
Never exposes unredacted payloads, audio, or credentials.
"""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field


class WebhookAckResponse(BaseModel):
    """Standard acknowledgement returned to webhook callers."""

    status: Literal["processed", "duplicate_ignored", "ignored"]
    provider: Literal["livekit", "exotel"]
    external_event_id: str | None = None
    call_id: uuid.UUID | None = None
    detail: str = Field(default="ok")
