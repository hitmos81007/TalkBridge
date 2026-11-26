"""
Sanitized server-side FCM HTTP v1 push dispatcher for Mode A (Internet Call) and Mode B alerts.
Exchanges service-account RS256 JWT for OAuth2 access tokens and sends data-only wakeups.
Never logs secrets, tokens, phone numbers, or conversational audio/transcripts.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import decrypt_push_token, get_device_secret
from app.models.device import DevicePushToken

logger = logging.getLogger("talkbridge.push_dispatcher")

FCM_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
GOOGLE_OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"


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


@dataclass(frozen=True)
class PushDeliveryReport:
    """Structured delivery summary without exposing raw FCM tokens or credentials."""

    attempted: int = 0
    succeeded: int = 0
    failed: int = 0
    deactivated_tokens: int = 0
    blocked_reason: str | None = None

    @property
    def ok(self) -> bool:
        return self.blocked_reason is None and self.succeeded > 0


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
    """Fallback metadata-only dispatcher retained for explicit logging-only diagnostics."""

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
        return True


class FcmHttpV1PushDispatcher(PushDispatcher):
    """
    Real Firebase Cloud Messaging HTTP v1 dispatcher using OAuth2 Service Account RS256 JWT.
    - Decrypts DevicePushToken.token_ciphertext via device secret.
    - Retries transient 429/5xx errors once with short backoff.
    - Deactivates permanently invalid tokens (UNREGISTERED / 404).
    - Reports CONFIGURATION_BLOCKED honestly when server service-account credentials are unset.
    """

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        max_retries: int = 1,
    ) -> None:
        self._explicit_settings = settings
        self._transport = transport
        self._max_retries = max_retries
        self._cached_access_token: str | None = None
        self._cached_token_expiry: float = 0.0
        self.last_delivery_report: PushDeliveryReport | None = None

    def _resolve_settings(self) -> Settings:
        return self._explicit_settings if self._explicit_settings is not None else get_settings()

    @staticmethod
    def _load_service_account(raw_cfg: str | None) -> dict[str, Any] | None:
        if not raw_cfg or not raw_cfg.strip():
            return None
        candidate = raw_cfg.strip()
        try:
            if candidate.startswith("{"):
                data = json.loads(candidate)
            else:
                path = Path(candidate)
                if not path.is_file():
                    return None
                data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if not isinstance(data, dict):
            return None
        if not data.get("client_email") or not data.get("private_key"):
            return None
        return data

    async def _get_access_token(
        self,
        client: httpx.AsyncClient,
        service_account: dict[str, Any],
    ) -> str:
        now = time.time()
        if self._cached_access_token and now < (self._cached_token_expiry - 60.0):
            return self._cached_access_token

        token_uri = str(service_account.get("token_uri") or GOOGLE_OAUTH_TOKEN_URL)
        claims = {
            "iss": service_account["client_email"],
            "scope": FCM_SCOPE,
            "aud": token_uri,
            "iat": int(now),
            "exp": int(now) + 3600,
        }
        headers = {}
        if service_account.get("private_key_id"):
            headers["kid"] = str(service_account["private_key_id"])
        assertion = jwt.encode(
            claims,
            service_account["private_key"],
            algorithm="RS256",
            headers=headers or None,
        )
        resp = await client.post(
            token_uri,
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": assertion,
            },
        )
        resp.raise_for_status()
        body = resp.json()
        access_token = str(body["access_token"])
        expires_in = float(body.get("expires_in", 3600))
        self._cached_access_token = access_token
        self._cached_token_expiry = now + expires_in
        return access_token

    @staticmethod
    def _is_permanent_token_error(resp: httpx.Response) -> bool:
        if resp.status_code == 404:
            return True
        if resp.status_code == 400:
            try:
                body = resp.json()
                err = body.get("error", {})
                details = err.get("details", [])
                for d in details:
                    if isinstance(d, dict) and d.get("errorCode") in ("UNREGISTERED", "INVALID_ARGUMENT"):
                        return True
                msg = str(err.get("message", "")).upper()
                if "UNREGISTERED" in msg or "NOT A VALID FCM REGISTRATION TOKEN" in msg:
                    return True
            except Exception:
                return False
        return False

    @staticmethod
    def _build_fcm_message(*, raw_token: str, signal: IncomingCallSignal) -> dict[str, Any]:
        now = datetime.now(UTC)
        exp = signal.expires_at if signal.expires_at.tzinfo else signal.expires_at.replace(tzinfo=UTC)
        ttl_seconds = max(5, min(300, int((exp - now).total_seconds())))
        return {
            "message": {
                "token": raw_token,
                "data": {
                    "type": "incoming_call",
                    "call_session_id": str(signal.call_id),
                    "invitation_id": str(signal.invitation_id) if signal.invitation_id else "",
                    "call_type": signal.call_type,
                    "caller_label": signal.caller_label,
                    "my_language": signal.my_language,
                    "other_language": signal.other_language,
                    "expires_at": exp.isoformat(),
                },
                "android": {
                    "priority": "high",
                    "ttl": f"{ttl_seconds}s",
                },
            }
        }

    async def dispatch_with_report(
        self,
        *,
        signal: IncomingCallSignal,
        db: Session | None,
    ) -> PushDeliveryReport:
        settings = self._resolve_settings()
        service_account = self._load_service_account(settings.FCM_SERVICE_ACCOUNT_JSON)
        project_id = settings.FIREBASE_PROJECT_ID or (
            str(service_account["project_id"]) if service_account and service_account.get("project_id") else None
        )
        if not service_account or not project_id:
            report = PushDeliveryReport(blocked_reason="CONFIGURATION_BLOCKED")
            self.last_delivery_report = report
            logger.info("FCM dispatch skipped (CONFIGURATION_BLOCKED) call_id=%s", signal.call_id)
            return report

        if db is None:
            report = PushDeliveryReport(blocked_reason="NO_DATABASE_SESSION")
            self.last_delivery_report = report
            return report

        rows = list(
            db.scalars(
                select(DevicePushToken).where(
                    DevicePushToken.device_id == signal.recipient_device_id,
                    DevicePushToken.provider == "fcm",
                    DevicePushToken.active.is_(True),
                    DevicePushToken.token_ciphertext.isnot(None),
                )
            ).all()
        )
        if not rows:
            report = PushDeliveryReport(blocked_reason="NO_ACTIVE_PUSH_TOKENS")
            self.last_delivery_report = report
            return report

        secret = get_device_secret(settings)
        fcm_url = f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
        attempted = 0
        succeeded = 0
        failed = 0
        deactivated = 0

        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0), transport=self._transport) as client:
            try:
                access_token = await self._get_access_token(client, service_account)
            except Exception as exc:
                logger.warning("FCM OAuth token exchange failed call_id=%s err=%s", signal.call_id, type(exc).__name__)
                report = PushDeliveryReport(attempted=len(rows), failed=len(rows), blocked_reason="OAUTH_TOKEN_ERROR")
                self.last_delivery_report = report
                return report

            for row in rows:
                if not row.token_ciphertext:
                    continue
                try:
                    raw_token = decrypt_push_token(row.token_ciphertext, secret)
                except Exception:
                    row.active = False
                    deactivated += 1
                    failed += 1
                    continue

                attempted += 1
                payload = self._build_fcm_message(raw_token=raw_token, signal=signal)
                delivered = False
                for attempt in range(self._max_retries + 1):
                    try:
                        resp = await client.post(
                            fcm_url,
                            json=payload,
                            headers={"Authorization": f"Bearer {access_token}"},
                        )
                        if resp.status_code == 200:
                            succeeded += 1
                            delivered = True
                            break
                        if self._is_permanent_token_error(resp):
                            row.active = False
                            deactivated += 1
                            failed += 1
                            delivered = True
                            break
                        if resp.status_code in (429, 500, 502, 503, 504) and attempt < self._max_retries:
                            await asyncio.sleep(0.05 * (attempt + 1))
                            continue
                        failed += 1
                        delivered = True
                        break
                    except httpx.TransportError:
                        if attempt < self._max_retries:
                            await asyncio.sleep(0.05 * (attempt + 1))
                            continue
                        failed += 1
                        delivered = True
                        break
                if not delivered:
                    failed += 1

        if deactivated > 0:
            db.commit()

        report = PushDeliveryReport(
            attempted=attempted,
            succeeded=succeeded,
            failed=failed,
            deactivated_tokens=deactivated,
        )
        self.last_delivery_report = report
        return report

    async def send_incoming_call_signal(
        self,
        *,
        signal: IncomingCallSignal,
        db: Session | None,
    ) -> bool:
        report = await self.dispatch_with_report(signal=signal, db=db)
        return report.ok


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


_default_push_dispatcher: PushDispatcher = FcmHttpV1PushDispatcher()


def get_default_push_dispatcher() -> PushDispatcher:
    return _default_push_dispatcher
