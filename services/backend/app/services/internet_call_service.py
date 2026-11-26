"""
Authoritative Internet Call (Mode A) Invitation, Room Token, WebRTC Handshake,
Dual Consent, and Worker Lifecycle Control Plane Service.
"""

from __future__ import annotations

import hmac
import logging
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    extract_bearer_token,
    find_dev_device_by_invite_code,
    get_device_secret,
    get_worker_secret,
    normalize_invite_code,
    verify_worker_session_token,
)
from app.models.call import CallInvitation, CallSession
from app.models.device import AppDevice
from app.schemas.call import (
    ACTIVE_CALL_STATUSES,
    TERMINAL_CALL_STATUSES,
    CallEndRequest,
    CallSessionResponse,
    CallTokenResponse,
)
from app.schemas.internet_call import (
    CallInvitationResponse,
    InternetCallAcceptResponse,
    InternetCallActionResponse,
    InternetCallInviteCreate,
    InternetCallInviteResponse,
    InternetConsentRequest,
    InternetConsentResponse,
    InternetModeUpdateRequest,
    PendingInvitationsResponse,
    WorkerStatusUpdateRequest,
)
from app.services.call_session_service import (
    _dev_sessions,
    _record_event,
    apply_status_transition,
    decline_or_end_call,
    load_owned_session,
    resolve_app_room_token,
)
from app.services.livekit_service import (
    LiveKitSipGateway,
    generate_peer_room_token,
    get_app_room_name,
    get_peer_room_name,
)
from app.services.push_dispatcher import IncomingCallSignal, PushDispatcher
from app.services.worker_manager import WorkerCoordinator

logger = logging.getLogger("talkbridge.internet_calls")

# In-memory development store for CallInvitations when PostgreSQL DB is unconfigured
_dev_invitations: dict[str, CallInvitation] = {}
_dev_invite_idempotency: dict[tuple[str, str], uuid.UUID] = {}


def clear_dev_internet_stores() -> None:
    """Clears in-memory internet call invitation stores (for unit tests)."""
    _dev_invitations.clear()
    _dev_invite_idempotency.clear()


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _resolve_livekit_creds(settings: Settings) -> tuple[str, str, str]:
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
    return livekit_url, api_key, api_secret


def resolve_role_scoped_internet_token(
    *,
    session: CallSession,
    device: AppDevice,
    settings: Settings,
) -> CallTokenResponse:
    """
    Mints a least-privilege token strictly scoped by participant role:
    - Caller (session.device_id) -> tb-call-{id}-app
    - Recipient (session.peer_device_id) -> tb-call-{id}-peer
    """
    if session.status in TERMINAL_CALL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail=f"Call session '{session.id}' has already terminated ({session.status})",
        )
    if str(device.id) == str(session.device_id):
        return resolve_app_room_token(session=session, device=device, settings=settings)
    if session.peer_device_id is not None and str(device.id) == str(session.peer_device_id):
        livekit_url, api_key, api_secret = _resolve_livekit_creds(settings)
        room_name, token = generate_peer_room_token(
            api_key=api_key,
            api_secret=api_secret,
            session_id=session.id,
            peer_device_id=device.id,
            display_name=device.display_name,
        )
        return CallTokenResponse(
            server_url=livekit_url,
            room_name=room_name,
            token=token,
            expires_in=900,
        )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied: Device is not a participant of this call",
    )


def _to_invitation_response(inv: CallInvitation, viewer_device_id: uuid.UUID) -> CallInvitationResponse:
    direction = "outgoing" if str(inv.caller_device_id) == str(viewer_device_id) else "incoming"
    resp = CallInvitationResponse.model_validate(inv)
    resp.direction_for_viewer = direction  # type: ignore[assignment]
    return resp


def _expire_stale_invitations(db: Session | None, now: datetime) -> None:
    """Marks any past-deadline pending invitation and its waiting_for_app session as expired."""
    if db is not None:
        stale = list(
            db.scalars(
                select(CallInvitation).where(
                    CallInvitation.status == "pending",
                    CallInvitation.expires_at <= now,
                )
            )
        )
        for inv in stale:
            inv.status = "expired"
            inv.responded_at = now
            if inv.call_session_id is not None:
                sess = db.get(CallSession, inv.call_session_id)
                if sess is not None and sess.status == "waiting_for_app":
                    apply_status_transition(sess, "expired", now=now, end_reason="invitation_expired")
                    _record_event(db, sess.id, "internet_invite_expired", {"invitation_id": str(inv.id)})
        if stale:
            db.commit()
        return

    for inv in list(_dev_invitations.values()):
        if inv.status == "pending" and _as_utc(inv.expires_at) <= now:
            inv.status = "expired"
            inv.responded_at = now
            if inv.call_session_id is not None:
                sess = _dev_sessions.get(str(inv.call_session_id))
                if sess is not None and sess.status == "waiting_for_app":
                    apply_status_transition(sess, "expired", now=now, end_reason="invitation_expired")
                    _record_event(None, sess.id, "internet_invite_expired", {"invitation_id": str(inv.id)})


def _ensure_no_active_call_for_device(
    db: Session | None,
    device_id: uuid.UUID,
    *,
    exclude_session_id: uuid.UUID | None = None,
) -> None:
    if db is not None:
        stmt = select(CallSession).where(
            or_(CallSession.device_id == device_id, CallSession.peer_device_id == device_id),
            CallSession.status.in_(tuple(ACTIVE_CALL_STATUSES)),
        )
        if exclude_session_id is not None:
            stmt = stmt.where(CallSession.id != exclude_session_id)
        existing = db.scalars(stmt).first()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Device already has an active or pending call session ({existing.id})",
            )
        return

    for sess in _dev_sessions.values():
        if exclude_session_id is not None and str(sess.id) == str(exclude_session_id):
            continue
        is_participant = str(sess.device_id) == str(device_id) or (
            sess.peer_device_id is not None and str(sess.peer_device_id) == str(device_id)
        )
        if is_participant and sess.status in ACTIVE_CALL_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Device already has an active or pending call session ({sess.id})",
            )


def _lookup_recipient_by_invite_code(db: Session | None, invite_code: str) -> AppDevice | None:
    normalized = normalize_invite_code(invite_code)
    if db is not None:
        return db.scalars(select(AppDevice).where(func.upper(AppDevice.invite_code) == normalized)).first()
    return find_dev_device_by_invite_code(normalized)


def _load_invitation(
    db: Session | None,
    invitation_id: uuid.UUID,
    settings: Settings,
) -> CallInvitation:
    inv: CallInvitation | None = None
    if db is not None:
        inv = db.scalars(select(CallInvitation).where(CallInvitation.id == invitation_id)).first()
    if inv is None and settings.ENVIRONMENT == "development":
        inv = _dev_invitations.get(str(invitation_id))
    if inv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Call invitation '{invitation_id}' not found",
        )
    return inv


async def create_internet_invitation(
    *,
    payload: InternetCallInviteCreate,
    idempotency_key: str | None,
    caller_device: AppDevice,
    db: Session | None,
    settings: Settings,
    push_dispatcher: PushDispatcher,
) -> InternetCallInviteResponse:
    """Creates a one-time expiring Mode A Internet Call invitation + caller -app session."""
    now = datetime.now(UTC)
    _expire_stale_invitations(db, now)

    effective_idem_key = idempotency_key or payload.idempotency_key
    if effective_idem_key:
        existing_inv: CallInvitation | None = None
        if db is not None:
            existing_inv = db.scalars(
                select(CallInvitation).where(
                    CallInvitation.caller_device_id == caller_device.id,
                    CallInvitation.idempotency_key == effective_idem_key,
                )
            ).first()
        else:
            existing_id = _dev_invite_idempotency.get((str(caller_device.id), effective_idem_key))
            if existing_id is not None:
                existing_inv = _dev_invitations.get(str(existing_id))

        if existing_inv is not None and existing_inv.call_session_id is not None:
            existing_sess = load_owned_session(
                session_id=existing_inv.call_session_id,
                device=caller_device,
                db=db,
                settings=settings,
            )
            token = (
                None
                if existing_sess.status in TERMINAL_CALL_STATUSES
                else resolve_app_room_token(session=existing_sess, device=caller_device, settings=settings)
            )
            return InternetCallInviteResponse(
                invitation=_to_invitation_response(existing_inv, caller_device.id),
                session=CallSessionResponse.model_validate(existing_sess),
                app_room_token=token,
                idempotent_replay=True,
            )

    recipient = _lookup_recipient_by_invite_code(db, payload.recipient_invite_code)
    if recipient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active TalkBridge recipient found for the provided invite code",
        )
    if str(recipient.id) == str(caller_device.id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot invite your own device to an internet call",
        )
    if recipient.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Recipient device is currently disabled",
        )

    _ensure_no_active_call_for_device(db, caller_device.id)

    session_id = uuid.uuid4()
    app_room = get_app_room_name(session_id)
    peer_room = get_peer_room_name(session_id)

    session = CallSession(
        id=session_id,
        device_id=caller_device.id,
        call_type="internet",
        peer_device_id=recipient.id,
        direction="outgoing",
        status="waiting_for_app",
        mode="passthrough",
        my_language=payload.my_language,
        other_language=payload.other_language,
        app_room_name=app_room,
        pstn_room_name=None,
        peer_room_name=peer_room,
        worker_status="idle",
        started_at=now,
        created_at=now,
    )

    expires_at = now + timedelta(seconds=payload.expires_in_seconds)
    caller_label = caller_device.display_name or f"TalkBridge User ({caller_device.invite_code or 'App'})"
    inv_id = uuid.uuid4()
    invitation = CallInvitation(
        id=inv_id,
        call_session_id=session_id,
        caller_device_id=caller_device.id,
        recipient_device_id=recipient.id,
        caller_display_name=caller_label[:64],
        caller_my_language=payload.my_language,
        caller_other_language=payload.other_language,
        status="pending",
        idempotency_key=effective_idem_key,
        expires_at=expires_at,
        created_at=now,
    )

    if db is not None:
        db.add(session)
        db.flush()
        db.add(invitation)
        _record_event(
            db,
            session_id,
            "internet_invite_created",
            {
                "call_type": "internet",
                "invitation_id": str(inv_id),
                "idempotency_key": effective_idem_key,
            },
        )
        db.commit()
        db.refresh(session)
        db.refresh(invitation)
    else:
        _dev_sessions[str(session_id)] = session
        _dev_invitations[str(inv_id)] = invitation
        if effective_idem_key:
            _dev_invite_idempotency[(str(caller_device.id), effective_idem_key)] = inv_id
        _record_event(
            None,
            session_id,
            "internet_invite_created",
            {
                "call_type": "internet",
                "invitation_id": str(inv_id),
                "idempotency_key": effective_idem_key,
            },
        )

    await push_dispatcher.send_incoming_call_signal(
        signal=IncomingCallSignal(
            recipient_device_id=recipient.id,
            call_id=session_id,
            invitation_id=inv_id,
            call_type="internet",
            caller_label=caller_label[:64],
            my_language=payload.other_language,
            other_language=payload.my_language,
            expires_at=expires_at,
        ),
        db=db,
    )

    app_token = resolve_app_room_token(session=session, device=caller_device, settings=settings)
    return InternetCallInviteResponse(
        invitation=_to_invitation_response(invitation, caller_device.id),
        session=CallSessionResponse.model_validate(session),
        app_room_token=app_token,
        idempotent_replay=False,
    )


def list_pending_invitations(
    *,
    current_device: AppDevice,
    db: Session | None,
) -> PendingInvitationsResponse:
    """Lists non-expired incoming/outgoing pending invitations and any active internet session."""
    now = datetime.now(UTC)
    _expire_stale_invitations(db, now)

    if db is not None:
        invs = list(
            db.scalars(
                select(CallInvitation)
                .where(
                    CallInvitation.status == "pending",
                    or_(
                        CallInvitation.recipient_device_id == current_device.id,
                        CallInvitation.caller_device_id == current_device.id,
                    ),
                )
                .order_by(CallInvitation.created_at.desc())
            )
        )
        active_sess = db.scalars(
            select(CallSession)
            .where(
                CallSession.call_type == "internet",
                or_(CallSession.device_id == current_device.id, CallSession.peer_device_id == current_device.id),
                CallSession.status.in_(tuple(ACTIVE_CALL_STATUSES)),
            )
            .order_by(CallSession.created_at.desc())
        ).first()
    else:
        invs = [
            inv
            for inv in _dev_invitations.values()
            if inv.status == "pending"
            and (
                str(inv.recipient_device_id) == str(current_device.id)
                or str(inv.caller_device_id) == str(current_device.id)
            )
        ]
        invs.sort(key=lambda x: _as_utc(x.created_at or now), reverse=True)
        active_sess = next(
            (
                s
                for s in _dev_sessions.values()
                if s.call_type == "internet"
                and s.status in ACTIVE_CALL_STATUSES
                and (str(s.device_id) == str(current_device.id) or str(s.peer_device_id) == str(current_device.id))
            ),
            None,
        )

    incoming = [
        _to_invitation_response(i, current_device.id)
        for i in invs
        if str(i.recipient_device_id) == str(current_device.id)
    ]
    outgoing = [
        _to_invitation_response(i, current_device.id) for i in invs if str(i.caller_device_id) == str(current_device.id)
    ]
    return PendingInvitationsResponse(
        incoming=incoming,
        outgoing=outgoing,
        active_session=CallSessionResponse.model_validate(active_sess) if active_sess is not None else None,
    )


async def accept_internet_invitation(
    *,
    invitation_id: uuid.UUID,
    current_device: AppDevice,
    db: Session | None,
    settings: Settings,
    worker_coordinator: WorkerCoordinator,
) -> InternetCallAcceptResponse:
    """
    Atomically accepts a pending one-time invitation for the intended recipient ONLY.
    Transitions CallSession to 'connecting' (never 'active' before WebRTC connections),
    starts the isolated (-app <-> -peer) interpreter worker, and returns a -peer token.
    """
    now = datetime.now(UTC)
    _expire_stale_invitations(db, now)

    inv = _load_invitation(db, invitation_id, settings)
    if str(inv.recipient_device_id) != str(current_device.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Only the invited recipient device can accept this call",
        )
    if inv.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail=f"Invitation can no longer be accepted (status: {inv.status})",
        )
    if inv.call_session_id is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Invitation has no linked call session")

    _ensure_no_active_call_for_device(db, current_device.id, exclude_session_id=inv.call_session_id)

    session = load_owned_session(
        session_id=inv.call_session_id,
        device=current_device,
        db=db,
        settings=settings,
        allow_peer=True,
    )
    if session.status in TERMINAL_CALL_STATUSES:
        inv.status = "expired"
        if db is not None:
            db.commit()
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=f"Session already terminated ({session.status})")

    inv.status = "accepted"
    inv.responded_at = now
    apply_status_transition(session, "connecting", now=now)

    peer_room = session.peer_room_name or get_peer_room_name(session.id)
    worker_state = await worker_coordinator.start_worker(
        call_id=session.id,
        call_type="internet",
        app_room_name=session.app_room_name,
        other_room_name=peer_room,
        my_language=session.my_language,
        other_language=session.other_language,
        caller_identity=str(session.device_id),
        other_identity=str(current_device.id),
        settings=settings,
    )
    session.worker_status = worker_state

    _record_event(
        db,
        session.id,
        "internet_invite_accepted",
        {"invitation_id": str(inv.id), "worker_status": worker_state},
    )
    if db is not None:
        db.commit()
        db.refresh(session)
        db.refresh(inv)

    peer_token = resolve_role_scoped_internet_token(session=session, device=current_device, settings=settings)
    return InternetCallAcceptResponse(
        invitation=_to_invitation_response(inv, current_device.id),
        session=CallSessionResponse.model_validate(session),
        peer_room_token=peer_token,
    )


async def decline_or_cancel_invitation(
    *,
    invitation_id: uuid.UUID,
    current_device: AppDevice,
    action: str,
    db: Session | None,
    settings: Settings,
    sip_gateway: LiveKitSipGateway,
    worker_coordinator: WorkerCoordinator,
) -> InternetCallActionResponse:
    """Declines (recipient-only) or cancels (caller-only) a pending invitation and closes its session."""
    now = datetime.now(UTC)
    _expire_stale_invitations(db, now)

    inv = _load_invitation(db, invitation_id, settings)
    if action == "decline" and str(inv.recipient_device_id) != str(current_device.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Only the recipient can decline this invitation",
        )
    if action == "cancel" and str(inv.caller_device_id) != str(current_device.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Only the caller can cancel this invitation",
        )
    if inv.status == "accepted":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Invitation was already accepted; end the call session instead",
        )
    if inv.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail=f"Invitation is no longer active (status: {inv.status})",
        )

    inv.status = "declined" if action == "decline" else "cancelled"
    inv.responded_at = now
    if db is not None:
        db.commit()
        db.refresh(inv)

    if inv.call_session_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked call session not found")

    session = load_owned_session(
        session_id=inv.call_session_id,
        device=current_device,
        db=db,
        settings=settings,
        allow_peer=True,
    )
    end_res = await decline_or_end_call(
        session=session,
        req=CallEndRequest(reason="app_declined" if action == "decline" else "caller_cancelled"),
        db=db,
        sip_gateway=sip_gateway,
        is_decline=(action == "decline"),
        worker_coordinator=worker_coordinator,
    )
    return InternetCallActionResponse(
        invitation=_to_invitation_response(inv, current_device.id),
        session=end_res.session,
    )


async def reconcile_internet_call_state(
    *,
    call_id: uuid.UUID,
    current_device: AppDevice,
    db: Session | None,
    settings: Settings,
    sip_gateway: LiveKitSipGateway,
) -> CallSessionResponse:
    """
    Reconciles server-observed LiveKit room participant presence for caller (-app) and peer (-peer).
    Updates connection timestamps ONLY when matching participant identity is verified on LiveKit.
    """
    session = load_owned_session(
        session_id=call_id,
        device=current_device,
        db=db,
        settings=settings,
        allow_peer=True,
    )
    if session.call_type != "internet" or session.status in TERMINAL_CALL_STATUSES:
        return CallSessionResponse.model_validate(session)

    now = datetime.now(UTC)
    app_parts = await sip_gateway.list_room_participants(session.app_room_name)
    peer_parts = await sip_gateway.list_room_participants(session.peer_room_name) if session.peer_room_name else []

    caller_present = any(p.identity == str(session.device_id) for p in app_parts)
    peer_present = session.peer_device_id is not None and any(
        p.identity == str(session.peer_device_id) for p in peer_parts
    )

    changed = False
    if caller_present and session.caller_webrtc_connected_at is None:
        session.caller_webrtc_connected_at = now
        changed = True
    if peer_present and session.peer_webrtc_connected_at is None:
        session.peer_webrtc_connected_at = now
        changed = True

    if (
        session.status == "connecting"
        and session.caller_webrtc_connected_at is not None
        and session.peer_webrtc_connected_at is not None
    ):
        apply_status_transition(session, "active", now=now)
        _record_event(db, session.id, "internet_call_reconciled_active", {})
        changed = True

    if changed and db is not None:
        db.commit()
        db.refresh(session)
    return CallSessionResponse.model_validate(session)


async def confirm_internet_webrtc_connected(
    *,
    call_id: uuid.UUID,
    current_device: AppDevice,
    db: Session | None,
    settings: Settings,
    sip_gateway: LiveKitSipGateway,
) -> CallSessionResponse:
    """
    Verifies caller or recipient presence via server-side LiveKit room participants (or verified webhook)
    before recording WebRTC connection. Client assertions alone are REJECTED (409 Conflict).
    Only activates the Internet Call once invitation is accepted AND both sides are verified connected.
    """
    session = load_owned_session(
        session_id=call_id,
        device=current_device,
        db=db,
        settings=settings,
        allow_peer=True,
    )
    if session.call_type != "internet":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Endpoint is only for internet calls")
    if session.status in TERMINAL_CALL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail=f"Call session already terminated ({session.status})",
        )

    now = datetime.now(UTC)
    role = "caller" if str(current_device.id) == str(session.device_id) else "peer"
    target_room = session.app_room_name if role == "caller" else session.peer_room_name
    already_verified_via_webhook = (
        session.caller_webrtc_connected_at is not None
        if role == "caller"
        else session.peer_webrtc_connected_at is not None
    )

    if not already_verified_via_webhook:
        participants = await sip_gateway.list_room_participants(target_room or "")
        is_present_on_server = any(p.identity == str(current_device.id) for p in participants)
        if not is_present_on_server:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"LiveKit server does not show participant '{current_device.id}' connected in canonical room '{target_room}'",
            )
        if role == "caller":
            session.caller_webrtc_connected_at = now
        else:
            session.peer_webrtc_connected_at = now

    # Also reconcile counterpart server presence if available
    other_room = session.peer_room_name if role == "caller" else session.app_room_name
    other_id = session.peer_device_id if role == "caller" else session.device_id
    if other_room and other_id is not None:
        other_parts = await sip_gateway.list_room_participants(other_room)
        if any(p.identity == str(other_id) for p in other_parts):
            if role == "caller" and session.peer_webrtc_connected_at is None:
                session.peer_webrtc_connected_at = now
            elif role == "peer" and session.caller_webrtc_connected_at is None:
                session.caller_webrtc_connected_at = now

    if (
        session.status == "connecting"
        and session.caller_webrtc_connected_at is not None
        and session.peer_webrtc_connected_at is not None
    ):
        apply_status_transition(session, "active", now=now)

    _record_event(
        db,
        session.id,
        "internet_webrtc_connected",
        {"role": role, "status": session.status, "livekit_verified": True},
    )
    if db is not None:
        db.commit()
        db.refresh(session)
    return CallSessionResponse.model_validate(session)


async def submit_internet_consent(
    *,
    call_id: uuid.UUID,
    req: InternetConsentRequest,
    current_device: AppDevice,
    db: Session | None,
    settings: Settings,
    worker_coordinator: WorkerCoordinator,
) -> InternetConsentResponse:
    """Records or revokes caller/peer explicit AI interpretation consent."""
    session = load_owned_session(
        session_id=call_id,
        device=current_device,
        db=db,
        settings=settings,
        allow_peer=True,
    )
    if session.call_type != "internet":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Dual consent endpoint is for internet calls"
        )
    if session.status in TERMINAL_CALL_STATUSES:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=f"Call already terminated ({session.status})")

    now = datetime.now(UTC)
    role = "caller" if str(current_device.id) == str(session.device_id) else "peer"
    if req.consented:
        if role == "caller" and session.consent_notice_at is None:
            session.consent_notice_at = now
        elif role == "peer" and session.peer_consent_confirmed_at is None:
            session.peer_consent_confirmed_at = now
    else:
        if role == "caller":
            session.consent_notice_at = None
        else:
            session.peer_consent_confirmed_at = None
        if session.mode == "translated":
            await worker_coordinator.request_mode_change(
                call_id=session.id,
                target_mode="passthrough",
                consent_confirmed=False,
            )
            session.mode = "passthrough"

    _record_event(
        db,
        session.id,
        "internet_consent_updated",
        {"role": role, "consented": req.consented},
    )
    if db is not None:
        db.commit()
        db.refresh(session)

    caller_ok = session.consent_notice_at is not None
    peer_ok = session.peer_consent_confirmed_at is not None
    return InternetConsentResponse(
        session=CallSessionResponse.model_validate(session),
        caller_consented=caller_ok,
        peer_consented=peer_ok,
        both_consented=caller_ok and peer_ok,
    )


async def change_internet_call_mode(
    *,
    call_id: uuid.UUID,
    req: InternetModeUpdateRequest,
    current_device: AppDevice,
    db: Session | None,
    settings: Settings,
    worker_coordinator: WorkerCoordinator,
) -> InternetCallActionResponse:
    """
    Synchronizes passthrough <-> translated mode across caller/peer, backend, and the live worker.
    Strictly verifies active state, dual consent, worker health, and positive worker ack
    BEFORE persisting mode changes in CallSession. Fails closed on any worker mismatch or error.
    """
    session = load_owned_session(
        session_id=call_id,
        device=current_device,
        db=db,
        settings=settings,
        allow_peer=True,
    )
    if session.call_type != "internet":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Use /v1/calls/{id}/mode for PSTN calls")
    if session.status in TERMINAL_CALL_STATUSES:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=f"Call terminated ({session.status})")
    if session.status != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Translation can only be enabled while call is active (current: {session.status})",
        )

    now = datetime.now(UTC)
    both_consented = session.consent_notice_at is not None and session.peer_consent_confirmed_at is not None
    if req.mode == "translated" and not both_consented:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Both internet call participants must accept AI translation consent first",
        )

    runtime_status = worker_coordinator.get_worker_status(session.id)
    if runtime_status != "ready":
        session.worker_status = runtime_status
        if session.mode == "translated":
            session.mode = "passthrough"
        _record_event(
            db,
            session.id,
            "mode_sync_failed",
            {"requested_mode": req.mode, "worker_status": runtime_status},
        )
        if db is not None:
            db.commit()
            db.refresh(session)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Interpreter worker not ready (status: {runtime_status}); failing closed",
        )

    rec = worker_coordinator.get_worker_record(session.id)
    # If running with an embedded subprocess control URL (or FakeWorkerCoordinator), perform explicit sync
    if rec is not None and (rec.control_url is not None or not hasattr(worker_coordinator, "_spawn_subprocess")):
        sync = await worker_coordinator.request_mode_change(
            call_id=session.id,
            target_mode=req.mode,
            consent_confirmed=both_consented,
        )
        if not sync.ok:
            session.worker_status = "failed"
            session.mode = "passthrough"
            _record_event(
                db,
                session.id,
                "mode_sync_failed",
                {"requested_mode": req.mode, "reason": sync.reason or sync.worker_state},
            )
            if db is not None:
                db.commit()
                db.refresh(session)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Worker rejected or failed mode sync ({sync.reason or sync.worker_state}); failing closed",
            )
    elif rec is None or not rec.translation_ready:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Interpreter worker has no active control channel or translation pipeline; failing closed",
        )

    if req.mode == "translated" and session.translation_enabled_at is None:
        session.translation_enabled_at = now

    session.mode = req.mode
    _record_event(
        db,
        session.id,
        "mode_changed",
        {"mode": req.mode, "call_type": "internet", "worker_confirmed": True},
    )
    if db is not None:
        db.commit()
        db.refresh(session)

    return InternetCallActionResponse(session=CallSessionResponse.model_validate(session))


def update_worker_runtime_status(
    *,
    call_id: uuid.UUID,
    payload: WorkerStatusUpdateRequest,
    authorization_header: str | None = None,
    worker_secret_header: str | None = None,
    db: Session | None,
    settings: Settings,
    worker_coordinator: WorkerCoordinator,
) -> CallSessionResponse:
    """
    Authoritative worker status / heartbeat / PSTN consent callback protected by:
    1) Session-scoped tb_wrk.<payload>.<sig> Bearer token bound strictly to call_id, OR
    2) Dedicated WORKER_AUTH_SECRET via X-TalkBridge-Worker-Secret.
    Device auth secrets (DEVICE_AUTH_SECRET / tb_dev.*) and cross-session tokens are REJECTED.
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
            detail="Invalid or session-mismatched worker authorization credential",
        )

    session: CallSession | None = None
    if db is not None:
        session = db.scalars(select(CallSession).where(CallSession.id == call_id)).first()
    if session is None and settings.ENVIRONMENT == "development":
        session = _dev_sessions.get(str(call_id))
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Call session '{call_id}' not found")

    session.worker_status = payload.worker_status
    if payload.worker_status == "ready":
        worker_coordinator.mark_worker_ready(
            call_id,
            control_url=payload.control_url,
            pid=payload.pid,
            audio_mode=payload.audio_mode,
            translation_ready=payload.translation_ready,
        )
    elif payload.worker_status == "failed":
        worker_coordinator.mark_worker_failed(call_id, payload.reason or "worker_failed")
        if session.mode == "translated":
            session.mode = "passthrough"
    elif payload.worker_status == "stopped":
        if session.mode == "translated":
            session.mode = "passthrough"

    if payload.pstn_consent_played and session.consent_notice_at is None:
        session.consent_notice_at = datetime.now(UTC)

    _record_event(
        db,
        session.id,
        "worker_status_updated",
        {
            "worker_status": payload.worker_status,
            "pstn_consent_played": payload.pstn_consent_played,
            "translation_ready": payload.translation_ready,
        },
    )
    if db is not None:
        db.commit()
        db.refresh(session)
    return CallSessionResponse.model_validate(session)


async def end_internet_call(
    *,
    call_id: uuid.UUID,
    reason: str,
    current_device: AppDevice,
    db: Session | None,
    settings: Settings,
    sip_gateway: LiveKitSipGateway,
    worker_coordinator: WorkerCoordinator,
) -> InternetCallActionResponse:
    """Ends an internet call from either caller or recipient side and cleans up invite + rooms + worker."""
    session = load_owned_session(
        session_id=call_id,
        device=current_device,
        db=db,
        settings=settings,
        allow_peer=True,
    )
    # Mark any still-pending linked invitation cancelled/declined cleanly
    now = datetime.now(UTC)
    if db is not None:
        inv = db.scalars(select(CallInvitation).where(CallInvitation.call_session_id == call_id)).first()
    else:
        inv = next((i for i in _dev_invitations.values() if str(i.call_session_id) == str(call_id)), None)

    if inv is not None and inv.status == "pending":
        inv.status = "declined" if str(inv.recipient_device_id) == str(current_device.id) else "cancelled"
        inv.responded_at = now
        if db is not None:
            db.commit()
            db.refresh(inv)

    end_res = await decline_or_end_call(
        session=session,
        req=CallEndRequest(reason=reason),
        db=db,
        sip_gateway=sip_gateway,
        worker_coordinator=worker_coordinator,
    )
    return InternetCallActionResponse(
        invitation=_to_invitation_response(inv, current_device.id) if inv is not None else None,
        session=end_res.session,
    )
