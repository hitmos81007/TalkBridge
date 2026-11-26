"""
Verified Telephony & Media Webhook Ingestion Service.
Handles LiveKit signed JWT/SHA-256 webhooks and Exotel authenticated status callbacks
with replay protection, strict idempotency, terminal state protection, and sanitized metadata.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import time
import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs

from fastapi import HTTPException, Request, status
from livekit import api
from livekit.protocol import models as lk_models
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import _dev_devices_by_id
from app.models.call import CallEvent, CallSession
from app.models.device import AppDevice, UserPreference
from app.models.webhook import WebhookEvent
from app.schemas.call import TERMINAL_CALL_STATUSES
from app.schemas.webhook import WebhookAckResponse
from app.services.call_session_service import (
    _dev_events,
    _dev_sessions,
    apply_status_transition,
)
from app.services.livekit_service import get_app_room_name

logger = logging.getLogger("talkbridge.webhooks")

REPLAY_WINDOW_SECONDS = 300  # 5-minute replay guard

# Development in-memory webhook deduplication store
_dev_webhook_events: dict[tuple[str, str], WebhookEvent] = {}


def clear_dev_webhook_stores() -> None:
    """Clears in-memory webhook store for deterministic unit tests."""
    _dev_webhook_events.clear()


def _compute_sanitized_hash(sanitized_meta: dict[str, Any]) -> str:
    canonical = json.dumps(sanitized_meta, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _find_session_by_room_or_provider_id(
    db: Session | None,
    settings: Settings,
    *,
    room_name: str | None = None,
    provider_call_id: str | None = None,
) -> CallSession | None:
    if db is not None:
        if provider_call_id:
            sess = db.scalars(select(CallSession).where(CallSession.provider_call_id == provider_call_id)).first()
            if sess is not None:
                return sess
        if room_name:
            sess = db.scalars(
                select(CallSession).where(
                    (CallSession.pstn_room_name == room_name)
                    | (CallSession.app_room_name == room_name)
                    | (CallSession.peer_room_name == room_name)
                )
            ).first()
            if sess is not None:
                return sess

    if settings.ENVIRONMENT == "development":
        for sess in _dev_sessions.values():
            if provider_call_id and sess.provider_call_id == provider_call_id:
                return sess
            if room_name and (
                sess.pstn_room_name == room_name or sess.app_room_name == room_name or sess.peer_room_name == room_name
            ):
                return sess
    return None


def _check_duplicate_webhook(
    db: Session | None,
    provider: str,
    external_event_id: str | None,
) -> bool:
    if not external_event_id:
        return False
    if db is not None:
        existing = db.scalars(
            select(WebhookEvent).where(
                WebhookEvent.provider == provider,
                WebhookEvent.external_event_id == external_event_id,
            )
        ).first()
        return existing is not None
    return (provider, external_event_id) in _dev_webhook_events


def _parse_pstn_room_session_id(room_name: str | None) -> uuid.UUID | None:
    """Validates canonical `tb-call-{uuid}-pstn` room name and extracts session UUID."""
    if not room_name or not room_name.startswith("tb-call-") or not room_name.endswith("-pstn"):
        return None
    raw_id = room_name[len("tb-call-") : -len("-pstn")]
    try:
        return uuid.UUID(raw_id)
    except ValueError:
        return None


def _validate_inbound_pstn_room_name(room_name: str | None) -> tuple[bool, uuid.UUID | None]:
    """
    Validates an inbound LiveKit SIP room name without assuming a fabricated UUID.
    Supports both canonical `tb-call-{uuid}-pstn` and LiveKit `SIPDispatchRuleIndividual`
    prefix rooms (e.g. `tb-call-+919876543210_xyz` or `tb-pstn-...`).
    Never permits `-app` or `-peer` rooms or arbitrary non-prefixed room names.
    """
    if not room_name or any(ch.isspace() for ch in room_name) or len(room_name) > 128:
        return False, None
    if room_name.endswith(("-app", "-peer")):
        return False, None
    if not room_name.startswith(("tb-call-", "tb-pstn-")):
        return False, None
    return True, _parse_pstn_room_session_id(room_name)


def _resolve_active_device_for_did(
    db: Session | None,
    settings: Settings,
    did_e164: str | None,
) -> tuple[AppDevice | None, str | None]:
    """
    Resolves an assigned Exophone DID to exactly one active AppDevice.
    Never falls back to an unrestricted default device.
    """
    if not did_e164:
        return None, "Missing called DID number on inbound SIP event"
    normalized = did_e164.strip()
    matches: list[AppDevice] = []
    if db is not None:
        matches = list(db.scalars(select(AppDevice).where(AppDevice.assigned_did_e164 == normalized)).all())
    if not matches and settings.ENVIRONMENT == "development":
        matches = [d for d in _dev_devices_by_id.values() if d.assigned_did_e164 == normalized]

    if not matches:
        return None, f"Unknown or unassigned DID '{normalized}'"
    if len(matches) > 1:
        return None, f"Ambiguous DID assignment for '{normalized}'"

    target = matches[0]
    if target.status != "active":
        return None, f"Target device '{target.id}' is inactive ({target.status})"
    return target, None


def _bootstrap_inbound_pstn_session(
    *,
    db: Session | None,
    settings: Settings,
    room_name: str | None,
    participant_identity: str | None,
    attributes: dict[str, Any],
    sip_call_id: str | None,
    sip_call_status: str | None,
) -> tuple[CallSession | None, str]:
    """
    Idempotently bootstraps an incoming Mode B CallSession from an authenticated LiveKit SIP webhook.
    Rejects unknown DIDs, arbitrary room names, and inactive devices.
    """
    valid_room, parsed_session_id = _validate_inbound_pstn_room_name(room_name)
    if not valid_room:
        return None, "Invalid or non-canonical PSTN room name for inbound SIP bootstrap"

    existing = _find_session_by_room_or_provider_id(
        db,
        settings,
        room_name=room_name,
        provider_call_id=sip_call_id,
    )
    if existing is not None:
        return existing, "existing"

    session_id = parsed_session_id or uuid.uuid4()

    did_e164 = (
        str(
            attributes.get("sip.trunkPhoneNumber")
            or attributes.get("sip.calledNumber")
            or attributes.get("sip.to")
            or ""
        ).strip()
        or None
    )
    caller_e164 = str(attributes.get("sip.phoneNumber") or attributes.get("sip.from") or "").strip() or None

    device, reject_reason = _resolve_active_device_for_did(db, settings, did_e164)
    if device is None:
        return None, reject_reason or "DID resolution failed"

    my_lang = "ta-IN"
    other_lang = "te-IN"
    if db is not None:
        pref = db.scalars(select(UserPreference).where(UserPreference.device_id == device.id)).first()
        if pref is not None:
            my_lang = pref.my_language
            other_lang = pref.other_language

    now = datetime.now(UTC)
    initial_status = (
        "waiting_for_app" if (sip_call_status or "ringing") in ("ringing", "dialing", "active") else "created"
    )
    session = CallSession(
        id=session_id,
        device_id=device.id,
        call_type="regular_number",
        direction="incoming",
        status=initial_status,
        mode="passthrough",
        worker_status="idle",
        my_language=my_lang,
        other_language=other_lang,
        caller_e164=caller_e164,
        callee_e164=did_e164,
        did_e164=did_e164,
        app_room_name=get_app_room_name(session_id),
        pstn_room_name=room_name,
        provider_call_id=sip_call_id,
        sip_participant_identity=participant_identity,
        started_at=now,
        created_at=now,
    )
    if db is not None:
        db.add(session)
        db.flush()
    else:
        _dev_sessions[str(session_id)] = session
    return session, "bootstrapped"


def _persist_webhook_and_call_event(
    *,
    db: Session | None,
    provider: str,
    external_event_id: str | None,
    call_id: uuid.UUID | None,
    sanitized_meta: dict[str, Any],
    webhook_status: str,
    call_event_type: str | None = None,
) -> None:
    now = datetime.now(UTC)
    wh = WebhookEvent(
        id=uuid.uuid4(),
        provider=provider,
        external_event_id=external_event_id,
        call_id=call_id,
        payload_hash=_compute_sanitized_hash(sanitized_meta),
        status=webhook_status,
        received_at=now,
        processed_at=now if webhook_status in ("processed", "ignored") else None,
    )
    if db is not None:
        db.add(wh)
        if call_id is not None and call_event_type:
            db.add(
                CallEvent(
                    id=uuid.uuid4(),
                    call_id=call_id,
                    event_type=call_event_type,
                    event_metadata=sanitized_meta,
                    created_at=now,
                )
            )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise
    else:
        if external_event_id:
            _dev_webhook_events[(provider, external_event_id)] = wh
        if call_id is not None and call_event_type:
            _dev_events.append(
                CallEvent(
                    id=uuid.uuid4(),
                    call_id=call_id,
                    event_type=call_event_type,
                    event_metadata=sanitized_meta,
                    created_at=now,
                )
            )


def verify_livekit_webhook_event(
    *,
    raw_body: str,
    authorization: str | None,
    settings: Settings,
) -> Any:
    """
    Verifies LiveKit signed JWT + raw body SHA-256 hash via official WebhookReceiver.
    Fails closed when LiveKit credentials are unconfigured or signature/hash fails.
    """
    if not (settings.LIVEKIT_API_KEY and settings.LIVEKIT_API_SECRET):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LiveKit webhook verification unavailable: credentials unconfigured",
        )
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing LiveKit Authorization webhook signature",
        )

    try:
        verifier = api.TokenVerifier(settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET)
        receiver = api.WebhookReceiver(verifier)
        event = receiver.receive(raw_body, authorization)
    except Exception as exc:
        logger.warning("LiveKit webhook verification failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid LiveKit webhook signature or body hash mismatch",
        ) from exc

    # Replay protection using event.created_at when populated
    created_at = getattr(event, "created_at", 0) or 0
    if created_at > 0 and abs(time.time() - float(created_at)) > REPLAY_WINDOW_SECONDS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="LiveKit webhook timestamp outside replay window",
        )
    return event


def _map_disconnect_reason(reason_val: Any) -> str:
    name = str(reason_val or "unknown")
    return name[:64]


def process_livekit_webhook(
    *,
    raw_body: str,
    authorization: str | None,
    db: Session | None,
    settings: Settings,
) -> WebhookAckResponse:
    """Authenticates and idempotently processes a LiveKit room/SIP webhook event."""
    event = verify_livekit_webhook_event(
        raw_body=raw_body,
        authorization=authorization,
        settings=settings,
    )

    event_name: str = getattr(event, "event", "") or "unknown"
    external_event_id: str | None = getattr(event, "id", None) or None
    room_name: str | None = getattr(event.room, "name", None) if getattr(event, "room", None) else None

    participant = getattr(event, "participant", None)
    participant_kind = getattr(participant, "kind", None) if participant else None
    participant_identity = getattr(participant, "identity", None) if participant else None
    attributes = dict(getattr(participant, "attributes", {}) or {}) if participant else {}
    sip_call_status = attributes.get("sip.callStatus")
    sip_call_id = attributes.get("sip.callID") or attributes.get("sip.callId")
    disconnect_reason = getattr(participant, "disconnect_reason", None) if participant else None

    if external_event_id and _check_duplicate_webhook(db, "livekit", external_event_id):
        return WebhookAckResponse(
            status="duplicate_ignored",
            provider="livekit",
            external_event_id=external_event_id,
            detail="Duplicate webhook event ignored",
        )

    session = _find_session_by_room_or_provider_id(
        db,
        settings,
        room_name=room_name,
        provider_call_id=sip_call_id,
    )

    sanitized_meta = {
        "event": event_name,
        "room": room_name,
        "participant_kind": str(participant_kind) if participant_kind is not None else None,
        "sip_call_status": sip_call_status,
        "disconnect_reason": _map_disconnect_reason(disconnect_reason) if disconnect_reason else None,
    }

    is_sip_event = participant_kind == lk_models.ParticipantInfo.Kind.SIP or (
        _validate_inbound_pstn_room_name(room_name)[0] and sip_call_status is not None
    )

    if session is None:
        if (
            is_sip_event
            and event_name in ("participant_joined", "room_started")
            and (sip_call_status or "ringing") != "hangup"
        ):
            bootstrapped, bootstrap_msg = _bootstrap_inbound_pstn_session(
                db=db,
                settings=settings,
                room_name=room_name,
                participant_identity=participant_identity,
                attributes=attributes,
                sip_call_id=sip_call_id,
                sip_call_status=sip_call_status,
            )
            if bootstrapped is not None:
                _persist_webhook_and_call_event(
                    db=db,
                    provider="livekit",
                    external_event_id=external_event_id,
                    call_id=bootstrapped.id,
                    sanitized_meta={**sanitized_meta, "inbound_did": bootstrapped.did_e164},
                    webhook_status="processed",
                    call_event_type="inbound_pstn_received",
                )
                return WebhookAckResponse(
                    status="processed",
                    provider="livekit",
                    external_event_id=external_event_id,
                    call_id=bootstrapped.id,
                    detail="Inbound PSTN DID session bootstrapped",
                )
            sanitized_meta["bootstrap_rejected"] = bootstrap_msg

        _persist_webhook_and_call_event(
            db=db,
            provider="livekit",
            external_event_id=external_event_id,
            call_id=None,
            sanitized_meta=sanitized_meta,
            webhook_status="ignored",
        )
        return WebhookAckResponse(
            status="ignored",
            provider="livekit",
            external_event_id=external_event_id,
            detail=sanitized_meta.get("bootstrap_rejected") or "No matching CallSession found",
        )

    # Terminal state protection: never resurrect ended/failed/expired calls
    if session.status in TERMINAL_CALL_STATUSES:
        _persist_webhook_and_call_event(
            db=db,
            provider="livekit",
            external_event_id=external_event_id,
            call_id=session.id,
            sanitized_meta=sanitized_meta,
            webhook_status="ignored",
        )
        return WebhookAckResponse(
            status="ignored",
            provider="livekit",
            external_event_id=external_event_id,
            call_id=session.id,
            detail=f"Ignored out-of-order event for terminal session ({session.status})",
        )

    target_status: str | None = None
    end_reason: str | None = None
    now = datetime.now(UTC)
    is_sip = participant_kind == lk_models.ParticipantInfo.Kind.SIP or (
        room_name is not None and room_name.endswith("-pstn") and sip_call_status is not None
    )

    if session.call_type == "internet":
        # Strictly verify canonical room and expected caller/peer identities; ignore 3rd parties & never use SIP events
        if event_name == "participant_joined":
            if room_name == session.app_room_name and participant_identity == str(session.device_id):
                if session.caller_webrtc_connected_at is None:
                    session.caller_webrtc_connected_at = now
            elif (
                session.peer_room_name is not None
                and room_name == session.peer_room_name
                and session.peer_device_id is not None
                and participant_identity == str(session.peer_device_id)
            ):
                if session.peer_webrtc_connected_at is None:
                    session.peer_webrtc_connected_at = now
            else:
                sanitized_meta["ignored_unexpected_participant"] = True

            if (
                session.status == "connecting"
                and session.caller_webrtc_connected_at is not None
                and session.peer_webrtc_connected_at is not None
            ):
                target_status = "active"
        elif event_name == "participant_left":
            if room_name == session.app_room_name and participant_identity == str(session.device_id):
                if session.status == "active":
                    target_status = "ended"
                    end_reason = "caller_disconnected"
            elif (
                session.peer_room_name is not None
                and room_name == session.peer_room_name
                and session.peer_device_id is not None
                and participant_identity == str(session.peer_device_id)
            ):
                if session.status == "active":
                    target_status = "ended"
                    end_reason = "peer_disconnected"
        elif event_name == "room_finished" and session.status in ("connecting", "active"):
            target_status = "ended"
            end_reason = "livekit_room_finished"
    elif is_sip and sip_call_status:
        if sip_call_status in ("dialing", "ringing"):
            target_status = "ringing"
        elif sip_call_status == "active":
            target_status = "active"
        elif sip_call_status == "hangup":
            reason_str = _map_disconnect_reason(disconnect_reason)
            if "REJECTED" in reason_str or "UNAVAILABLE" in reason_str or "FAILURE" in reason_str:
                target_status = "failed"
            else:
                target_status = "ended"
            end_reason = f"sip_hangup:{reason_str}"[:64]
    elif event_name == "participant_left" and participant_kind == lk_models.ParticipantInfo.Kind.SIP:
        target_status = "ended"
        end_reason = "sip_participant_left"
    elif event_name == "room_finished" and session.status in ("connecting", "ringing", "active"):
        target_status = "ended"
        end_reason = "livekit_room_finished"

    applied = True
    if target_status is not None:
        applied = apply_status_transition(session, target_status, end_reason=end_reason)

    webhook_status = "processed" if applied else "ignored"
    try:
        _persist_webhook_and_call_event(
            db=db,
            provider="livekit",
            external_event_id=external_event_id,
            call_id=session.id,
            sanitized_meta=sanitized_meta,
            webhook_status=webhook_status,
            call_event_type=f"livekit_{event_name}" if applied else None,
        )
    except IntegrityError:
        return WebhookAckResponse(
            status="duplicate_ignored",
            provider="livekit",
            external_event_id=external_event_id,
            call_id=session.id,
            detail="Concurrent duplicate webhook ignored",
        )

    return WebhookAckResponse(
        status="processed" if applied else "ignored",
        provider="livekit",
        external_event_id=external_event_id,
        call_id=session.id,
    )


async def stop_worker_if_terminal(
    db: Session | None,
    call_id: uuid.UUID | None,
    worker_coordinator: Any = None,
) -> None:
    """Stop any running worker subprocess once a webhook moves the session into a terminal state."""
    if call_id is None:
        return
    session: CallSession | None = None
    if db is not None:
        session = db.execute(select(CallSession).where(CallSession.id == call_id)).scalar_one_or_none()
    else:
        session = _dev_sessions.get(call_id) or _dev_sessions.get(str(call_id))  # type: ignore[arg-type]
    if session is not None and session.status in TERMINAL_CALL_STATUSES:
        coord = worker_coordinator
        if coord is None:
            from app.services.worker_manager import get_default_worker_coordinator

            coord = get_default_worker_coordinator()
        await coord.stop_worker(call_id)


def verify_exotel_webhook_request(
    *,
    request: Request,
    settings: Settings,
) -> None:
    """
    Verifies Exotel callback authenticity using the configured shared webhook token
    (via Bearer, HTTP Basic auth password, X-TalkBridge-Webhook-Token header, or query token)
    with constant-time comparison and HTTPS enforcement outside development.
    Fails closed when EXOTEL_WEBHOOK_TOKEN is unconfigured.
    """
    expected_token = settings.EXOTEL_WEBHOOK_TOKEN
    if not expected_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Exotel webhook verification unavailable: EXOTEL_WEBHOOK_TOKEN unconfigured",
        )

    # Enforce HTTPS outside local development
    proto = request.headers.get("x-forwarded-proto", request.url.scheme).lower()
    if not settings.ENVIRONMENT == "development" and proto != "https":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="HTTPS is required for Exotel webhook callbacks",
        )

    candidate: str | None = None
    auth_header = request.headers.get("authorization")
    if auth_header:
        parts = auth_header.strip().split(None, 1)
        if len(parts) == 2:
            scheme, creds = parts[0].lower(), parts[1]
            if scheme == "bearer":
                candidate = creds
            elif scheme == "basic":
                try:
                    decoded = base64.b64decode(creds).decode("utf-8")
                    if ":" in decoded:
                        _, candidate = decoded.split(":", 1)
                except Exception:
                    candidate = None

    if candidate is None:
        candidate = request.headers.get("x-talkbridge-webhook-token") or request.query_params.get("token")

    if not candidate or not hmac.compare_digest(candidate, expected_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing Exotel webhook authentication token",
        )


def _parse_exotel_payload(raw_bytes: bytes, content_type: str) -> dict[str, Any]:
    text = raw_bytes.decode("utf-8", errors="replace")
    if "application/json" in content_type.lower():
        data = json.loads(text) if text.strip() else {}
        return data if isinstance(data, dict) else {}
    # Form-urlencoded (Exotel default)
    parsed = parse_qs(text, keep_blank_values=False)
    return {k: v[0] for k, v in parsed.items() if v}


def process_exotel_webhook(
    *,
    request: Request,
    raw_bytes: bytes,
    db: Session | None,
    settings: Settings,
) -> WebhookAckResponse:
    """Authenticates and idempotently processes an Exotel telephony status callback."""
    verify_exotel_webhook_request(request=request, settings=settings)

    content_type = request.headers.get("content-type", "")
    try:
        payload = _parse_exotel_payload(raw_bytes, content_type)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Malformed Exotel webhook payload",
        ) from exc

    call_sid = str(payload.get("CallSid") or payload.get("call_sid") or "").strip()
    raw_status = str(payload.get("Status") or payload.get("status") or "").strip().lower()
    event_type = str(payload.get("EventType") or payload.get("event_type") or "status_callback").strip()
    explicit_event_id = str(payload.get("EventId") or payload.get("RequestId") or "").strip()

    if not call_sid or not raw_status:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Exotel webhook requires CallSid and Status",
        )

    # Optional timestamp replay check if Unix timestamp provided
    ts_raw = payload.get("Timestamp") or payload.get("timestamp")
    if ts_raw is not None:
        try:
            ts_val = float(ts_raw)
            if abs(time.time() - ts_val) > REPLAY_WINDOW_SECONDS:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Exotel webhook timestamp outside replay window",
                )
        except ValueError:
            pass

    external_event_id = explicit_event_id or f"{call_sid}:{raw_status}:{event_type}"
    if _check_duplicate_webhook(db, "exotel", external_event_id):
        return WebhookAckResponse(
            status="duplicate_ignored",
            provider="exotel",
            external_event_id=external_event_id,
            detail="Duplicate Exotel callback ignored",
        )

    session = _find_session_by_room_or_provider_id(db, settings, provider_call_id=call_sid)
    sanitized_meta = {
        "call_sid": call_sid,
        "provider_status": raw_status,
        "event_type": event_type,
        "direction": payload.get("Direction"),
    }

    if session is None:
        _persist_webhook_and_call_event(
            db=db,
            provider="exotel",
            external_event_id=external_event_id,
            call_id=None,
            sanitized_meta=sanitized_meta,
            webhook_status="ignored",
        )
        return WebhookAckResponse(
            status="ignored",
            provider="exotel",
            external_event_id=external_event_id,
            detail="No CallSession matches CallSid",
        )

    if session.status in TERMINAL_CALL_STATUSES:
        _persist_webhook_and_call_event(
            db=db,
            provider="exotel",
            external_event_id=external_event_id,
            call_id=session.id,
            sanitized_meta=sanitized_meta,
            webhook_status="ignored",
        )
        return WebhookAckResponse(
            status="ignored",
            provider="exotel",
            external_event_id=external_event_id,
            call_id=session.id,
            detail=f"Ignored out-of-order callback for terminal session ({session.status})",
        )

    exotel_status_map: dict[str, tuple[str, str | None]] = {
        "initiated": ("connecting", None),
        "ringing": ("ringing", None),
        "in-progress": ("active", None),
        "answered": ("active", None),
        "completed": ("ended", "exotel_completed"),
        "busy": ("failed", "busy"),
        "no-answer": ("failed", "no_answer"),
        "failed": ("failed", "provider_failed"),
        "canceled": ("ended", "caller_canceled"),
    }
    mapped = exotel_status_map.get(raw_status)
    applied = False
    if mapped is not None:
        target_status, end_reason = mapped
        applied = apply_status_transition(session, target_status, end_reason=end_reason)

    try:
        _persist_webhook_and_call_event(
            db=db,
            provider="exotel",
            external_event_id=external_event_id,
            call_id=session.id,
            sanitized_meta=sanitized_meta,
            webhook_status="processed" if applied else "ignored",
            call_event_type=f"exotel_{raw_status}" if applied else None,
        )
    except IntegrityError:
        return WebhookAckResponse(
            status="duplicate_ignored",
            provider="exotel",
            external_event_id=external_event_id,
            call_id=session.id,
            detail="Concurrent duplicate Exotel callback ignored",
        )

    return WebhookAckResponse(
        status="processed" if applied else "ignored",
        provider="exotel",
        external_event_id=external_event_id,
        call_id=session.id,
    )


async def dispatch_inbound_pstn_push_if_waiting(
    db: Session | None,
    call_id: uuid.UUID,
    *,
    settings: Settings,
    push_dispatcher: Any,
) -> bool:
    """
    Dispatches a metadata-only FCM wakeup for a newly bootstrapped inbound Mode B DID session.
    Safe no-op when FCM server credentials or device push tokens are absent.
    """
    from datetime import timedelta

    from app.services.push_dispatcher import IncomingCallSignal

    session = _find_session_by_room_or_provider_id(db, settings, room_name=None, provider_call_id=None)
    if db is not None:
        session = db.get(CallSession, call_id)
    elif str(call_id) in _dev_sessions:
        session = _dev_sessions[str(call_id)]

    if session is None or session.direction != "incoming" or session.status != "waiting_for_app":
        return False

    signal = IncomingCallSignal(
        recipient_device_id=session.device_id,
        call_id=session.id,
        invitation_id=None,
        call_type="regular_number",
        caller_label=session.caller_e164 or "Regular Phone Caller",
        my_language=session.my_language,
        other_language=session.other_language,
        expires_at=datetime.now(UTC) + timedelta(seconds=60),
    )
    try:
        return bool(await push_dispatcher.send_incoming_call_signal(signal=signal, db=db))
    except Exception:
        return False
