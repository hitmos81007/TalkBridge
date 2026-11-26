"""
Call management, session control plane, and LiveKit room token route handlers.
Implements Document 05 specifications with strict device ownership verification.
"""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import get_current_device
from app.db.session import get_db
from app.models.device import AppDevice
from app.schemas.call import (
    TERMINAL_CALL_STATUSES,
    CallActionResponse,
    CallEndRequest,
    CallModeUpdateRequest,
    CallOutgoingResponse,
    CallSessionCreate,
    CallSessionResponse,
    CallTokenRequest,
    CallTokenResponse,
)
from app.services.call_session_service import (
    accept_call_session,
    change_call_mode,
    confirm_pstn_remote_consent,
    decline_or_end_call,
    initiate_outgoing_call,
    list_pending_incoming_pstn_calls,
    load_owned_session,
    record_pstn_disclosure_published,
    register_dev_call_session,
    resolve_app_room_token,
)
from app.services.livekit_service import LiveKitCloudSipGateway, LiveKitSipGateway
from app.services.pstn_readiness_service import evaluate_pstn_readiness
from app.services.worker_manager import WorkerCoordinator, get_worker_coordinator

logger = logging.getLogger("talkbridge.calls")
router = APIRouter(prefix="/calls", tags=["Calls"])


def get_sip_gateway(settings: Settings = Depends(get_settings)) -> LiveKitSipGateway:
    """Dependency providing LiveKit SIP Gateway (overridable in unit tests)."""
    return LiveKitCloudSipGateway(settings)


__all__ = ["router", "register_dev_call_session", "get_sip_gateway"]


@router.get(
    "/pstn/readiness",
    summary="Evaluate PSTN Provider Readiness",
    description="Returns sanitized inbound and outbound Mode B (Exotel + LiveKit SIP) readiness without leaking secrets.",
)
async def get_pstn_readiness(
    probe: bool = False,
    current_device: AppDevice = Depends(get_current_device),
    settings: Settings = Depends(get_settings),
    sip_gateway: LiveKitSipGateway = Depends(get_sip_gateway),
) -> dict[str, object]:
    _ = current_device
    report = await evaluate_pstn_readiness(
        settings=settings,
        sip_gateway=sip_gateway,
        probe_external=probe,
    )
    return report.to_dict()


@router.post(
    "/outgoing",
    response_model=CallOutgoingResponse,
    status_code=status.HTTP_200_OK,
    summary="Initiate Outgoing PSTN Call",
    description="Creates a call session, mints App-room token, originates PSTN SIP leg, and starts isolated worker.",
)
async def create_outgoing_call(
    payload: CallSessionCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    sip_gateway: LiveKitSipGateway = Depends(get_sip_gateway),
    worker_coordinator: WorkerCoordinator = Depends(get_worker_coordinator),
) -> CallOutgoingResponse:
    return await initiate_outgoing_call(
        payload=payload,
        idempotency_key=idempotency_key,
        device=current_device,
        db=db,
        settings=settings,
        sip_gateway=sip_gateway,
        worker_coordinator=worker_coordinator,
    )


@router.get(
    "/incoming/pending",
    response_model=list[CallSessionResponse],
    summary="List Pending Incoming PSTN DID Calls",
    description="Returns incoming regular-number DID calls awaiting App user acceptance.",
)
def get_pending_incoming_calls(
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[CallSessionResponse]:
    return list_pending_incoming_pstn_calls(device=current_device, db=db, settings=settings)


@router.get(
    "/{call_id}",
    response_model=CallSessionResponse,
    summary="Get Call Session State",
    description="Fetches authoritative call lifecycle state for the owning device.",
)
def get_call_session(
    call_id: uuid.UUID,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CallSessionResponse:
    session = load_owned_session(session_id=call_id, device=current_device, db=db, settings=settings)
    return CallSessionResponse.model_validate(session)


@router.post(
    "/{call_id}/mode",
    response_model=CallActionResponse,
    summary="Update Call Translation Mode",
    description="Toggles passthrough vs translated mode after authoritative worker readiness, audible disclosure, and positive remote consent.",
)
async def update_call_mode(
    call_id: uuid.UUID,
    payload: CallModeUpdateRequest,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    worker_coordinator: WorkerCoordinator = Depends(get_worker_coordinator),
) -> CallActionResponse:
    session = load_owned_session(session_id=call_id, device=current_device, db=db, settings=settings)
    return await change_call_mode(
        session=session,
        req=payload,
        db=db,
        worker_coordinator=worker_coordinator,
    )


@router.post(
    "/{call_id}/pstn-disclosure",
    response_model=CallActionResponse,
    summary="Record Audible PSTN AI Disclosure Published",
    description="Authenticated worker callback confirming the Tamil/Telugu disclosure notice was published into -pstn.",
)
def confirm_pstn_disclosure(
    call_id: uuid.UUID,
    authorization: str | None = Header(default=None),
    x_talkbridge_worker_secret: str | None = Header(default=None, alias="X-TalkBridge-Worker-Secret"),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CallActionResponse:
    return record_pstn_disclosure_published(
        call_id=call_id,
        authorization_header=authorization,
        worker_secret_header=x_talkbridge_worker_secret,
        db=db,
        settings=settings,
    )


@router.post(
    "/{call_id}/pstn-consent-confirm",
    response_model=CallActionResponse,
    summary="Confirm Positive PSTN Participant AI Consent",
    description="Authenticated worker/telephony callback recording positive human agreement (never caller-spoofable).",
)
def confirm_pstn_consent(
    call_id: uuid.UUID,
    authorization: str | None = Header(default=None),
    x_talkbridge_worker_secret: str | None = Header(default=None, alias="X-TalkBridge-Worker-Secret"),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CallActionResponse:
    return confirm_pstn_remote_consent(
        call_id=call_id,
        authorization_header=authorization,
        worker_secret_header=x_talkbridge_worker_secret,
        db=db,
        settings=settings,
    )


@router.post(
    "/{call_id}/accept",
    response_model=CallActionResponse,
    summary="Accept Incoming Call",
    description="Accepts a waiting incoming call in passthrough mode, starts isolated worker, and issues App room token.",
)
async def accept_incoming(
    call_id: uuid.UUID,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    worker_coordinator: WorkerCoordinator = Depends(get_worker_coordinator),
) -> CallActionResponse:
    session = load_owned_session(session_id=call_id, device=current_device, db=db, settings=settings)
    return await accept_call_session(
        session=session,
        device=current_device,
        db=db,
        settings=settings,
        worker_coordinator=worker_coordinator,
    )


@router.post(
    "/{call_id}/decline",
    response_model=CallActionResponse,
    summary="Decline Incoming Call",
    description="Declines a pending incoming call and cleans up SIP/LiveKit rooms.",
)
async def decline_incoming(
    call_id: uuid.UUID,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    sip_gateway: LiveKitSipGateway = Depends(get_sip_gateway),
    worker_coordinator: WorkerCoordinator = Depends(get_worker_coordinator),
) -> CallActionResponse:
    session = load_owned_session(session_id=call_id, device=current_device, db=db, settings=settings)
    return await decline_or_end_call(
        session=session,
        req=CallEndRequest(reason="app_declined"),
        db=db,
        sip_gateway=sip_gateway,
        is_decline=True,
        worker_coordinator=worker_coordinator,
    )


@router.post(
    "/{call_id}/end",
    response_model=CallActionResponse,
    summary="End Call Session",
    description="Idempotently terminates a call session and closes both LiveKit rooms and SIP leg.",
)
async def end_call(
    call_id: uuid.UUID,
    payload: CallEndRequest | None = None,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    sip_gateway: LiveKitSipGateway = Depends(get_sip_gateway),
    worker_coordinator: WorkerCoordinator = Depends(get_worker_coordinator),
) -> CallActionResponse:
    session = load_owned_session(session_id=call_id, device=current_device, db=db, settings=settings)
    return await decline_or_end_call(
        session=session,
        req=payload or CallEndRequest(),
        db=db,
        sip_gateway=sip_gateway,
        is_decline=False,
        worker_coordinator=worker_coordinator,
    )


@router.post(
    "/token",
    response_model=CallTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Get App Room LiveKit Token",
    description="Issues an authenticated, short-lived LiveKit token scoped strictly to the App room.",
)
def get_call_room_token(
    payload: CallTokenRequest,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CallTokenResponse:
    """
    Issues a LiveKit room token for the caller.
    - Strictly checks that the requested call_session_id exists (404) and belongs to current_device (403).
    - Checks terminal status matching DB check constraints ('ended', 'failed', 'expired') -> 410 Gone.
    - Strictly scopes the token to the isolated App room (tb-call-{session_id}-app).
    """
    session = load_owned_session(
        session_id=payload.call_session_id,
        device=current_device,
        db=db,
        settings=settings,
    )

    if session.status in TERMINAL_CALL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail=f"Call session '{payload.call_session_id}' has already terminated ({session.status})",
        )

    try:
        return resolve_app_room_token(session=session, device=current_device, settings=settings)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to generate LiveKit token: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate media room token",
        ) from exc
