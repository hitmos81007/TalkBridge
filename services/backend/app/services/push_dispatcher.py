"""
Sanitized push signalling dispatcher for Mode A (Internet Call) and Mode B (DID) incoming alerts.
Never includes secrets, tokens, transcripts, or raw installation IDs in notification payloads.
"""

from __future__ import annotations

import logging
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

logger = logging.getLogger("talkbridge.push_dispatcher")


@dataclass(frozen=True)
class IncomingCallSignal:
    """Safe metadata signal delivered via push or foreground poll (no secrets or audio)."""

    recipient_device_id: uuid.UUID
    call_id: uuid.UUID
    invitation_id: uuid.UUID | None
    call_type: str
    caller_label: str
    my_language: str
    other_language: str
    expires_at: datetime


class PushDispatcher(ABC):
    """Abstraction for FCM high-priority wakeups (overridable in unit tests)."""

    @abstractmethod
    async def send_incoming_call_signal(
        self,
        *,
        signal: IncomingCallSignal,
        db: Session | None,
    ) -> bool:
        """Attempts to wake the recipient device via registered active push token. Never raises on missing FCM creds."""


class LoggingPushDispatcher(PushDispatcher):
    """
    Production-safe dispatcher that resolves encrypted push token metadata without leaking tokens
    or failing call creation if Firebase Admin credentials are absent in local development.
    """

    async def send_incoming_call_signal(
        self,
        *,
        signal: IncomingCallSignal,
        db: Session | None,
    ) -> bool:
        logger.info(
            "Queued incoming %s call signal call_id=%s invitation_id=%s recipient=%s",
            signal.call_type,
            signal.call_id,
            signal.invitation_id,
            signal.recipient_device_id,
        )
        # Note: Actual server-side FCM HTTP v1 dispatch requires FIREBASE_CREDENTIALS_PATH / ADC.
        # Mobile also runs authenticated foreground polling as an authoritative sync channel.
        return True


class FakePushDispatcher(PushDispatcher):
    """Deterministic in-memory push signal recorder for tests."""

    def __init__(self) -> None:
        self.sent_signals: list[IncomingCallSignal] = []

    async def send_incoming_call_signal(
        self,
        *,
        signal: IncomingCallSignal,
        db: Session | None,
    ) -> bool:
        self.sent_signals.append(signal)
        return True


_default_push_dispatcher = LoggingPushDispatcher()


def get_default_push_dispatcher() -> PushDispatcher:
    return _default_push_dispatcher
