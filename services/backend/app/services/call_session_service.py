"""
Authoritative Call Session Control Plane Service.
Manages lifecycle state transitions, idempotency, rate limits, destination allowlists,
SIP participant creation, room cleanup, and technical audit events.
"""

from __future__ import annotations

import hmac
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    extract_bearer_token,
    get_device_secret,
    get_worker_secret,
    verify_worker_session_token,
)
from app.models.call import CallEvent, CallSession
from app.models.device import AppDevice
from app.schemas.call import (
    ACTIVE_CALL_STATUSES,
    TERMINAL_CALL_STATUSES,
    CallActionResponse,
    CallEndRequest,
    CallModeUpdateRequest,
    CallOutgoingResponse,
    CallSessionCreate,
    CallSessionResponse,
    CallTokenResponse,
)
from app.services.livekit_service import (
    LiveKitSipError,
    LiveKitSipGateway,
    generate_app_room_token,
    get_app_room_name,
    get_pstn_room_name,
)
from app.services.worker_manager import WorkerCoordinator, get_default_worker_coordinator

logger = logging.getLogger("talkbridge.call_control")

# Explicit finite state machine transition table per Document 03 & Document 05
ALLOWED_CALL_TRANSITIONS: dict[str, set[str]] = {
    "created": {"ringing", "waiting_for_app", "connecting", "ending", "ended", "failed", "expired"},
    "waiting_for_app": {"connecting", "active", "ending", "ended", "failed", "expired"},
    "ringing": {"connecting", "active", "ending", "ended", "failed", "expired"},
    "connecting": {"ringing", "active", "ending", "ended", "failed", "expired"},
    "active": {"ending", "ended", "failed"},
    "ending": {"ended", "failed"},
    "ended": set(),
    "failed": set(),
    "expired": set(),
}

# In-memory development stores (used only when PostgreSQL DB is unconfigured in local dev)
_dev_sessions: dict[str, CallSession] = {}
_dev_events: list[CallEvent] = []
_dev_idempotency: dict[tuple[str, str], uuid.UUID] = {}


def clear_dev_call_stores() -> None:
    """Clears in-memory development stores (intended for unit tests)."""
    _dev_sessions.clear()
    _dev_events.clear()
    _dev_idempotency.clear()


def register_dev_call_session(session: CallSession) -> None:
    """Helper for testing or development when database is unconfigured."""
    if session.created_at is None:
        session.created_at = datetime.now(UTC)
    if not getattr(session, "call_type", None):
        session.call_type = "regular_number"
    if not getattr(session, "worker_status", None):
        session.worker_status = "idle"
    _dev_sessions[str(session.id)] = session


def can_transition_status(current: str, target: str) -> bool:
    """Returns True if transitioning from current status to target status is permitted."""
    if current == target:
        return True
    if current in TERMINAL_CALL_STATUSES:
        return False
    return target in ALLOWED_CALL_TRANSITIONS.get(current, set())


def apply_status_transition(
    session: CallSession,
    target_status: str,
    *,
    now: datetime | None = None,
    end_reason: str | None = None,
) -> bool:
    """
    Applies a validated status transition to CallSession.
    Returns True if applied (or idempotent match), False if rejected (e.g., terminal/out-of-order).
    """
    if session.status == target_status:
        return True
    if not can_transition_status(session.status, target_status):
        return False

    ts = now or datetime.now(UTC)
    session.status = target_status
    if target_status == "active" and session.answered_at is None:
        session.answered_at = ts
    if target_status in TERMINAL_CALL_STATUSES:
        if session.ended_at is None:
            session.ended_at = ts
        if end_reason and not session.end_reason:
            session.end_reason = end_reason[:64]
    return True


def resolve_app_room_token(
    *,
    session: CallSession,
    device: AppDevice,
    settings: Settings,
) -> CallTokenResponse:
    """Mints an App-room-scoped JWT token for the owning device."""
    livekit_url = settings.LIVEKIT_URL or "wss://livekit.talkbridge.internal"
    api_key = settings.LIVEKIT_API_KEY
    api_secret = settings.LIVEKIT_API_SECRET

    if not api_key or not api_secret:
        if settings.is_production:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="LiveKit media service credentials are not configured",
            )
        api_key = "talkbridge-dev-key"
        api_secret = get_device_secret(settings)

    room_name, token = generate_app_room_token(
        api_key=api_key,
        api_secret=api_secret,
        session_id=session.id,
        device_id=device.id,
        display_name=device.display_name,
    )
    return CallTokenResponse(
        server_url=livekit_url,
        room_name=room_name,
        token=token,
        expires_in=900,
    )


def _record_event(
    db: Session | None,
    call_id: uuid.UUID,
    event_type: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Appends an audit-safe technical CallEvent (never transcripts, audio, or secrets)."""
    evt = CallEvent(
        id=uuid.uuid4(),
        call_id=call_id,
        event_type=event_type,
        event_metadata=metadata or {},
        created_at=datetime.now(UTC),
    )
    if db is not None:
        db.add(evt)
    else:
        _dev_events.append(evt)


def _find_session_by_idempotency_key(
    db: Session | None,
    device_id: uuid.UUID,
    idem_key: str,
) -> CallSession | None:
    if db is not None:
        stmt = (
            select(CallSession)
            .join(CallEvent, CallEvent.call_id == CallSession.id)
            .where(
                CallSession.device_id == device_id,
                CallEvent.event_type == "call_created",
                CallEvent.event_metadata["idempotency_key"].astext == idem_key,
            )
            .order_by(CallSession.created_at.desc())
        )
        return db.scalars(stmt).first()

    existing_id = _dev_idempotency.get((str(device_id), idem_key))
    if existing_id is not None:
        return _dev_sessions.get(str(existing_id))
    return None


def _check_allowlist(destination_e164: str, settings: Settings) -> None:
    allowlist = settings.allowed_destinations_list()
    if allowlist:
        if destination_e164 not in allowlist:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Destination number is not in DEMO_ALLOWED_DESTINATIONS allowlist",
            )
    elif settings.is_production:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Outbound dialing requires DEMO_ALLOWED_DESTINATIONS allowlist in production",
        )


def _check_rate_limit_and_active_call(
    db: Session | None,
    device_id: uuid.UUID,
    settings: Settings,
) -> None:
    window_start = datetime.now(UTC) - timedelta(minutes=1)
    max_per_min = settings.CALL_OUTGOING_RATE_LIMIT_PER_MINUTE

    if db is not None:
        recent_count = db.scalar(
            select(func.count(CallSession.id)).where(
                CallSession.device_id == device_id,
                CallSession.created_at >= window_start,
            )
        )
        if recent_count is not None and recent_count >= max_per_min:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Outbound call rate limit exceeded; try again shortly",
            )

        active_existing = db.scalars(
            select(CallSession).where(
                CallSession.device_id == device_id,
                CallSession.status.in_(tuple(ACTIVE_CALL_STATUSES)),
            )
        ).first()
        if active_existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Device already has an active call session ({active_existing.id})",
            )
    else:
        device_sessions = [s for s in _dev_sessions.values() if str(s.device_id) == str(device_id)]
        recent = [s for s in device_sessions if (s.created_at or datetime.now(UTC)) >= window_start]
        if len(recent) >= max_per_min:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Outbound call rate limit exceeded; try again shortly",
            )
        for s in device_sessions:
            if s.status in ACTIVE_CALL_STATUSES:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Device already has an active call session ({s.id})",
                )


def load_owned_session(
    *,
    session_id: uuid.UUID,
    device: AppDevice,
    db: Session | None,
    settings: Settings,
    allow_peer: bool = False,
) -> CallSession:
    """Loads CallSession enforcing existence (404) and participant ownership verification (403)."""
    session: CallSession | None = None
    if db is not None:
        session = db.scalars(select(CallSession).where(CallSession.id == session_id)).first()
    if session is None and settings.ENVIRONMENT == "development":
        session = _dev_sessions.get(str(session_id))

    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Call session '{session_id}' not found",
        )
    is_owner = str(session.device_id) == str(device.id)
    is_peer = allow_peer and session.peer_device_id is not None and str(session.peer_device_id) == str(device.id)
    if not (is_owner or is_peer):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Call session belongs to another device",
        )
    return session


async def initiate_outgoing_call(
    *,
    payload: CallSessionCreate,
    idempotency_key: str | None,
    device: AppDevice,
    db: Session | None,
    settings: Settings,
    sip_gateway: LiveKitSipGateway,
    worker_coordinator: WorkerCoordinator | None = None,
) -> CallOutgoingResponse:
    """
    Creates an outgoing PSTN call session and requests SIP leg origination when configured.
    - Never marks a call 'active' merely because SIP creation succeeded; awaits authoritative signalling.
    - Prevents duplicate billable SIP attempts via idempotency keys and single-active-call invariant.
    """
    effective_idem_key = idempotency_key or payload.idempotency_key

    # 1. Idempotency replay check BEFORE rate-limit / active-call checks
    if effective_idem_key:
        existing = _find_session_by_idempotency_key(db, device.id, effective_idem_key)
        if existing is not None:
            token = None
            if existing.status not in TERMINAL_CALL_STATUSES:
                token = resolve_app_room_token(session=existing, device=device, settings=settings)
            return CallOutgoingResponse(
                session=CallSessionResponse.model_validate(existing),
                app_room_token=token,
                idempotent_replay=True,
            )

    # 2. Abuse prevention: destination allowlist, rate limit, single active call
    _check_allowlist(payload.destination_e164, settings)
    _check_rate_limit_and_active_call(db, device.id, settings)

    # 3. Create canonical session record
    now = datetime.now(UTC)
    session_id = uuid.uuid4()
    app_room = get_app_room_name(session_id)
    pstn_room = get_pstn_room_name(session_id)
    sip_identity = f"sip-{session_id.hex[:12]}"

    session = CallSession(
        id=session_id,
        device_id=device.id,
        call_type="regular_number",
        direction="outgoing",
        status="created",
        mode="passthrough",
        worker_status="idle",
        my_language=payload.my_language,
        other_language=payload.other_language,
        caller_e164=settings.EXOTEL_DID_E164,
        callee_e164=payload.destination_e164,
        did_e164=settings.EXOTEL_DID_E164,
        app_room_name=app_room,
        pstn_room_name=pstn_room,
        sip_participant_identity=sip_identity,
        started_at=now,
        created_at=now,
    )

    if db is not None:
        db.add(session)
        db.flush()
    else:
        _dev_sessions[str(session_id)] = session

    if effective_idem_key:
        if db is None:
            _dev_idempotency[(str(device.id), effective_idem_key)] = session_id

    _record_event(
        db,
        session_id,
        "call_created",
        {
            "direction": "outgoing",
            "idempotency_key": effective_idem_key,
            "my_language": payload.my_language,
            "other_language": payload.other_language,
        },
    )

    # 4. Verify SIP outbound readiness before originating external PSTN leg
    outbound_trunk_id = settings.LIVEKIT_SIP_OUTBOUND_TRUNK_ID
    if not outbound_trunk_id:
        apply_status_transition(session, "failed", now=now, end_reason="provider_sip_unconfigured")
        _record_event(db, session_id, "provider_unavailable", {"reason": "missing_outbound_sip_trunk"})
        if db is not None:
            db.commit()
            db.refresh(session)
        return CallOutgoingResponse(
            session=CallSessionResponse.model_validate(session),
            app_room_token=None,
        )

    # 5. Request SIP participant in isolated PSTN room (status remains 'connecting' until authoritative answer)
    try:
        sip_res = await sip_gateway.create_outbound_sip_participant(
            session_id=session_id,
            pstn_room_name=pstn_room,
            destination_e164=payload.destination_e164,
            sip_trunk_id=outbound_trunk_id,
            participant_identity=sip_identity,
            ringing_timeout_seconds=settings.INBOUND_RING_TIMEOUT_SECONDS,
            max_call_duration_seconds=settings.CALL_MAX_DURATION_SECONDS,
        )
        session.provider_call_id = sip_res.sip_call_id
        session.sip_participant_identity = sip_res.participant_identity
        apply_status_transition(session, "connecting", now=datetime.now(UTC))
        _record_event(
            db,
            session_id,
            "sip_origination_requested",
            {"pstn_room": pstn_room, "sip_call_id": sip_res.sip_call_id},
        )

        # 6. Start isolated two-room interpreter worker for Mode B regular_number call
        coordinator = worker_coordinator or get_default_worker_coordinator()
        worker_status = await coordinator.start_worker(
            call_id=session_id,
            call_type="regular_number",
            app_room_name=app_room,
            other_room_name=pstn_room,
            my_language=payload.my_language,
            other_language=payload.other_language,
            caller_identity=str(device.id),
            other_identity=sip_res.participant_identity,
            settings=settings,
        )
        session.worker_status = worker_status
        if worker_status == "failed":
            apply_status_transition(session, "failed", now=datetime.now(UTC), end_reason="worker_startup_failed")
            _record_event(db, session_id, "worker_startup_failed", {})
            if db is not None:
                db.commit()
                db.refresh(session)
            await sip_gateway.disconnect_call_rooms(
                app_room_name=app_room,
                pstn_room_name=pstn_room,
                peer_room_name=None,
                sip_participant_identity=sip_res.participant_identity,
            )
            return CallOutgoingResponse(
                session=CallSessionResponse.model_validate(session),
                app_room_token=None,
            )

        if db is not None:
            db.commit()
            db.refresh(session)

        app_token = resolve_app_room_token(session=session, device=device, settings=settings)
        return CallOutgoingResponse(
            session=CallSessionResponse.model_validate(session),
            app_room_token=app_token,
        )
    except LiveKitSipError as exc:
        apply_status_transition(session, "failed", now=datetime.now(UTC), end_reason=exc.code)
        _record_event(db, session_id, "sip_origination_failed", {"code": exc.code})
        if db is not None:
            db.commit()
            db.refresh(session)
        return CallOutgoingResponse(
            session=CallSessionResponse.model_validate(session),
            app_room_token=None,
        )


async def change_call_mode(
    *,
    session: CallSession,
    req: CallModeUpdateRequest,
    db: Session | None,
    worker_coordinator: WorkerCoordinator | None = None,
) -> CallActionResponse:
    """
    Switches between passthrough and translated mode for Mode B PSTN calls.
    Hardened security checks:
    - Ignores client-supplied worker_ready and consent_notice_played hints.
    - Verifies runtime worker readiness from WorkerCoordinator.
    - Verifies server-tracked audible PSTN disclosure (consent_notice_at).
    - Verifies positive remote PSTN agreement (peer_consent_confirmed_at).
    - Synchronizes mode with running worker BEFORE persisting session.mode.
    """
    if session.status in TERMINAL_CALL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail=f"Cannot change mode on terminated call ({session.status})",
        )
    if session.status != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Translation mode can only be toggled while call is active (current: {session.status})",
        )

    coordinator = worker_coordinator or get_default_worker_coordinator()
    now = datetime.now(UTC)

    if req.mode == "translated":
        runtime_status = coordinator.get_worker_status(session.id)
        if runtime_status != "ready":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Interpreter worker is not ready (status: {runtime_status}); failing closed",
            )
        if session.consent_notice_at is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Audible PSTN AI disclosure notice must be published before translated mode",
            )
        if session.peer_consent_confirmed_at is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Remote PSTN participant positive AI translation consent is required",
            )

        rec = coordinator.get_worker_record(session.id)
        if rec is not None and (rec.control_url is not None or not hasattr(coordinator, "_spawn_subprocess")):
            sync = await coordinator.request_mode_change(
                call_id=session.id,
                target_mode="translated",
                consent_confirmed=True,
            )
            if not sync.ok:
                session.mode = "passthrough"
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"Worker rejected translated mode ({sync.reason or sync.worker_state}); failing closed",
                )
        elif rec is None or not rec.translation_ready:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Interpreter worker pipeline unverified; failing closed",
            )

        if session.translation_enabled_at is None:
            session.translation_enabled_at = now
    else:
        rec = coordinator.get_worker_record(session.id)
        if (
            rec is not None
            and rec.status == "ready"
            and (rec.control_url is not None or not hasattr(coordinator, "_spawn_subprocess"))
        ):
            await coordinator.request_mode_change(
                call_id=session.id,
                target_mode="passthrough",
                consent_confirmed=False,
            )

    session.mode = req.mode
    _record_event(
        db,
        session.id,
        "mode_changed",
        {"mode": req.mode, "worker_confirmed": True},
    )
    if db is not None:
        db.commit()
        db.refresh(session)
    return CallActionResponse(session=CallSessionResponse.model_validate(session))


def list_pending_incoming_pstn_calls(
    *,
    device: AppDevice,
    db: Session | None,
    settings: Settings,
) -> list[CallSessionResponse]:
    """Lists active incoming regular-number DID calls awaiting App acceptance."""
    sessions: list[CallSession] = []
    if db is not None:
        sessions = list(
            db.scalars(
                select(CallSession)
                .where(
                    CallSession.device_id == device.id,
                    CallSession.call_type == "regular_number",
                    CallSession.direction == "incoming",
                    CallSession.status == "waiting_for_app",
                )
                .order_by(CallSession.created_at.desc())
            ).all()
        )
    elif settings.ENVIRONMENT == "development":
        sessions = [
            s
            for s in _dev_sessions.values()
            if str(s.device_id) == str(device.id)
            and s.call_type == "regular_number"
            and s.direction == "incoming"
            and s.status == "waiting_for_app"
        ]
        sessions.sort(key=lambda s: s.created_at or datetime.now(UTC), reverse=True)
    return [CallSessionResponse.model_validate(s) for s in sessions]


def record_pstn_disclosure_published(
    *,
    call_id: uuid.UUID,
    authorization_header: str | None,
    worker_secret_header: str | None,
    db: Session | None,
    settings: Settings,
) -> CallActionResponse:
    """
    Records that the isolated worker generated and published the audible Tamil/Telugu
    AI translation disclosure into the PSTN room. Strictly worker-authenticated.
    """
    worker_secret = get_worker_secret(settings)
    bearer = extract_bearer_token(authorization_header)
    authorized = False
    if bearer and verify_worker_session_token(bearer, call_id, worker_secret) is not None:
        authorized = True
    elif worker_secret_header and hmac.compare_digest(worker_secret_header, worker_secret):
        authorized = True

    if not authorized:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid worker authorization for PSTN disclosure confirmation",
        )

    session: CallSession | None = None
    if db is not None:
        session = db.scalars(select(CallSession).where(CallSession.id == call_id)).first()
    if session is None and settings.ENVIRONMENT == "development":
        session = _dev_sessions.get(str(call_id))
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Call session '{call_id}' not found")
    if session.status in TERMINAL_CALL_STATUSES:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=f"Call terminated ({session.status})")

    if session.consent_notice_at is None:
        session.consent_notice_at = datetime.now(UTC)
    _record_event(db, session.id, "pstn_disclosure_published", {})
    if db is not None:
        db.commit()
        db.refresh(session)
    return CallActionResponse(session=CallSessionResponse.model_validate(session))


def confirm_pstn_remote_consent(
    *,
    call_id: uuid.UUID,
    authorization_header: str | None,
    worker_secret_header: str | None,
    db: Session | None,
    settings: Settings,
) -> CallActionResponse:
    """
    Records verified remote PSTN participant consent (e.g. DTMF confirmation captured by telephony/worker).
    Restricted strictly to authenticated worker credentials (tb_wrk.* or WORKER_AUTH_SECRET).
    """
    worker_secret = get_worker_secret(settings)
    bearer = extract_bearer_token(authorization_header)
    authorized = False
    if bearer and verify_worker_session_token(bearer, call_id, worker_secret) is not None:
        authorized = True
    elif worker_secret_header and hmac.compare_digest(worker_secret_header, worker_secret):
        authorized = True

    if not authorized:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid worker authorization for PSTN remote consent confirmation",
        )

    session: CallSession | None = None
    if db is not None:
        session = db.scalars(select(CallSession).where(CallSession.id == call_id)).first()
    if session is None and settings.ENVIRONMENT == "development":
        session = _dev_sessions.get(str(call_id))
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Call session '{call_id}' not found")
    if session.status in TERMINAL_CALL_STATUSES:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=f"Call terminated ({session.status})")

    if session.peer_consent_confirmed_at is None:
        session.peer_consent_confirmed_at = datetime.now(UTC)
    _record_event(db, session.id, "pstn_remote_consent_confirmed", {})
    if db is not None:
        db.commit()
        db.refresh(session)
    return CallActionResponse(session=CallSessionResponse.model_validate(session))


async def accept_call_session(
    *,
    session: CallSession,
    device: AppDevice,
    db: Session | None,
    settings: Settings,
    worker_coordinator: WorkerCoordinator | None = None,
) -> CallActionResponse:
    """Accepts a pending incoming DID call in initial passthrough mode and issues app room token."""
    if session.status in TERMINAL_CALL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail=f"Incoming invitation already terminated ({session.status})",
        )
    if session.direction != "incoming":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only incoming call sessions can be accepted",
        )
    if session.status not in ("waiting_for_app", "connecting", "active"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Call cannot be accepted from state '{session.status}'",
        )

    if session.status == "waiting_for_app":
        apply_status_transition(session, "connecting", now=datetime.now(UTC))
        _record_event(db, session.id, "app_accepted", {"mode": session.mode})

    if session.call_type == "regular_number" and session.pstn_room_name:
        coordinator = worker_coordinator or get_default_worker_coordinator()
        worker_status = await coordinator.start_worker(
            call_id=session.id,
            call_type="regular_number",
            app_room_name=session.app_room_name,
            other_room_name=session.pstn_room_name,
            my_language=session.my_language,
            other_language=session.other_language,
            caller_identity=str(device.id),
            other_identity=session.sip_participant_identity,
            settings=settings,
        )
        session.worker_status = worker_status
        if worker_status == "failed":
            apply_status_transition(session, "failed", now=datetime.now(UTC), end_reason="worker_startup_failed")
            if db is not None:
                db.commit()
                db.refresh(session)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Interpreter worker failed to start for incoming call",
            )

    if db is not None:
        db.commit()
        db.refresh(session)

    token = resolve_app_room_token(session=session, device=device, settings=settings)
    return CallActionResponse(
        session=CallSessionResponse.model_validate(session),
        app_room_token=token,
    )


async def decline_or_end_call(
    *,
    session: CallSession,
    req: CallEndRequest,
    db: Session | None,
    sip_gateway: LiveKitSipGateway,
    is_decline: bool = False,
    worker_coordinator: WorkerCoordinator | None = None,
) -> CallActionResponse:
    """Idempotently terminates a call session and tears down both LiveKit rooms, SIP leg, and worker."""
    if session.status in TERMINAL_CALL_STATUSES:
        return CallActionResponse(session=CallSessionResponse.model_validate(session))

    reason = req.reason if not is_decline else "app_declined"
    apply_status_transition(session, "ended", now=datetime.now(UTC), end_reason=reason)
    if session.worker_status in ("starting", "ready"):
        session.worker_status = "stopped"
    _record_event(db, session.id, "declined" if is_decline else "ended", {"reason": reason})
    if db is not None:
        db.commit()
        db.refresh(session)

    coordinator = worker_coordinator or get_default_worker_coordinator()
    await coordinator.stop_worker(session.id)

    await sip_gateway.disconnect_call_rooms(
        app_room_name=session.app_room_name,
        pstn_room_name=session.pstn_room_name,
        peer_room_name=session.peer_room_name,
        sip_participant_identity=session.sip_participant_identity,
    )
    return CallActionResponse(session=CallSessionResponse.model_validate(session))
