"""
Internet Call (Mode A) API route handlers:
invitations, accept/decline/cancel, role-scoped LiveKit tokens (-app vs -peer),
WebRTC connection confirmation, dual AI consent, mode toggle, and cleanup.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy.orm import Session

from app.api.routes.calls import get_sip_gateway
from app.core.config import Settings, get_settings
from app.core.security import get_current_device
from app.db.session import get_db
from app.models.device import AppDevice
from app.schemas.call import CallEndRequest, CallSessionResponse, CallTokenResponse
from app.schemas.internet_call import (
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
from app.services.call_session_service import load_owned_session
from app.services.internet_call_service import (
    accept_internet_invitation,
    change_internet_call_mode,
    confirm_internet_webrtc_connected,
    create_internet_invitation,
    decline_or_cancel_invitation,
    end_internet_call,
    list_pending_invitations,
    reconcile_internet_call_state,
    resolve_role_scoped_internet_token,
    submit_internet_consent,
    update_worker_runtime_status,
)
from app.services.livekit_service import LiveKitSipGateway
from app.services.push_dispatcher import PushDispatcher, get_default_push_dispatcher
from app.services.worker_manager import WorkerCoordinator, get_worker_coordinator

router = APIRouter(prefix="/internet-calls", tags=["Internet Calls"])


def get_push_dispatcher() -> PushDispatcher:
    """Dependency providing PushDispatcher (overridable in tests)."""
    return get_default_push_dispatcher()


@router.post(
    "/invitations",
    response_model=InternetCallInviteResponse,
    status_code=status.HTTP_200_OK,
    summary="Create Internet Call Invitation",
)
async def create_invitation(
    payload: InternetCallInviteCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    push_dispatcher: PushDispatcher = Depends(get_push_dispatcher),
) -> InternetCallInviteResponse:
    return await create_internet_invitation(
        payload=payload,
        idempotency_key=idempotency_key,
        caller_device=current_device,
        db=db,
        settings=settings,
        push_dispatcher=push_dispatcher,
    )


@router.get(
    "/invitations/pending",
    response_model=PendingInvitationsResponse,
    summary="List Pending Internet Call Invitations",
)
def get_pending_invitations(
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
) -> PendingInvitationsResponse:
    return list_pending_invitations(current_device=current_device, db=db)


@router.post(
    "/invitations/{invitation_id}/accept",
    response_model=InternetCallAcceptResponse,
    summary="Accept Internet Call Invitation",
)
async def accept_invitation(
    invitation_id: uuid.UUID,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    worker_coordinator: WorkerCoordinator = Depends(get_worker_coordinator),
) -> InternetCallAcceptResponse:
    return await accept_internet_invitation(
        invitation_id=invitation_id,
        current_device=current_device,
        db=db,
        settings=settings,
        worker_coordinator=worker_coordinator,
    )


@router.post(
    "/invitations/{invitation_id}/decline",
    response_model=InternetCallActionResponse,
    summary="Decline Internet Call Invitation",
)
async def decline_invitation(
    invitation_id: uuid.UUID,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    sip_gateway: LiveKitSipGateway = Depends(get_sip_gateway),
    worker_coordinator: WorkerCoordinator = Depends(get_worker_coordinator),
) -> InternetCallActionResponse:
    return await decline_or_cancel_invitation(
        invitation_id=invitation_id,
        current_device=current_device,
        action="decline",
        db=db,
        settings=settings,
        sip_gateway=sip_gateway,
        worker_coordinator=worker_coordinator,
    )


@router.post(
    "/invitations/{invitation_id}/cancel",
    response_model=InternetCallActionResponse,
    summary="Cancel Outgoing Internet Call Invitation",
)
async def cancel_invitation(
    invitation_id: uuid.UUID,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    sip_gateway: LiveKitSipGateway = Depends(get_sip_gateway),
    worker_coordinator: WorkerCoordinator = Depends(get_worker_coordinator),
) -> InternetCallActionResponse:
    return await decline_or_cancel_invitation(
        invitation_id=invitation_id,
        current_device=current_device,
        action="cancel",
        db=db,
        settings=settings,
        sip_gateway=sip_gateway,
        worker_coordinator=worker_coordinator,
    )


@router.get(
    "/{call_id}",
    response_model=CallSessionResponse,
    summary="Get and Reconcile Internet Call Status",
)
async def get_internet_call(
    call_id: uuid.UUID,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    sip_gateway: LiveKitSipGateway = Depends(get_sip_gateway),
) -> CallSessionResponse:
    return await reconcile_internet_call_state(
        call_id=call_id,
        current_device=current_device,
        db=db,
        settings=settings,
        sip_gateway=sip_gateway,
    )


@router.post(
    "/{call_id}/token",
    response_model=CallTokenResponse,
    summary="Get Role-Scoped Internet Call Room Token",
)
def get_internet_call_token(
    call_id: uuid.UUID,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CallTokenResponse:
    session = load_owned_session(
        session_id=call_id,
        device=current_device,
        db=db,
        settings=settings,
        allow_peer=True,
    )
    return resolve_role_scoped_internet_token(session=session, device=current_device, settings=settings)


@router.post(
    "/{call_id}/connected",
    response_model=CallSessionResponse,
    summary="Reconcile WebRTC Connection Against LiveKit Room State",
)
async def confirm_webrtc_connected(
    call_id: uuid.UUID,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    sip_gateway: LiveKitSipGateway = Depends(get_sip_gateway),
) -> CallSessionResponse:
    return await confirm_internet_webrtc_connected(
        call_id=call_id,
        current_device=current_device,
        db=db,
        settings=settings,
        sip_gateway=sip_gateway,
    )


@router.post(
    "/{call_id}/consent",
    response_model=InternetConsentResponse,
    summary="Submit AI Translation Consent",
)
async def submit_consent(
    call_id: uuid.UUID,
    payload: InternetConsentRequest,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    worker_coordinator: WorkerCoordinator = Depends(get_worker_coordinator),
) -> InternetConsentResponse:
    return await submit_internet_consent(
        call_id=call_id,
        req=payload,
        current_device=current_device,
        db=db,
        settings=settings,
        worker_coordinator=worker_coordinator,
    )


@router.post(
    "/{call_id}/mode",
    response_model=InternetCallActionResponse,
    summary="Toggle Internet Call Translation Mode",
)
async def update_internet_call_mode(
    call_id: uuid.UUID,
    payload: InternetModeUpdateRequest,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    worker_coordinator: WorkerCoordinator = Depends(get_worker_coordinator),
) -> InternetCallActionResponse:
    return await change_internet_call_mode(
        call_id=call_id,
        req=payload,
        current_device=current_device,
        db=db,
        settings=settings,
        worker_coordinator=worker_coordinator,
    )


@router.post(
    "/{call_id}/worker-status",
    response_model=CallSessionResponse,
    summary="Authoritative Worker Readiness & PSTN Consent Callback",
)
def report_worker_status(
    call_id: uuid.UUID,
    payload: WorkerStatusUpdateRequest,
    authorization: str | None = Header(default=None),
    x_talkbridge_worker_secret: str | None = Header(default=None, alias="X-TalkBridge-Worker-Secret"),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    worker_coordinator: WorkerCoordinator = Depends(get_worker_coordinator),
) -> CallSessionResponse:
    return update_worker_runtime_status(
        call_id=call_id,
        payload=payload,
        authorization_header=authorization,
        worker_secret_header=x_talkbridge_worker_secret,
        db=db,
        settings=settings,
        worker_coordinator=worker_coordinator,
    )


@router.post(
    "/{call_id}/end",
    response_model=InternetCallActionResponse,
    summary="End Internet Call Session",
)
async def end_call(
    call_id: uuid.UUID,
    payload: CallEndRequest | None = None,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    sip_gateway: LiveKitSipGateway = Depends(get_sip_gateway),
    worker_coordinator: WorkerCoordinator = Depends(get_worker_coordinator),
) -> InternetCallActionResponse:
    return await end_internet_call(
        call_id=call_id,
        reason=(payload.reason if payload else "user_hangup"),
        current_device=current_device,
        db=db,
        settings=settings,
        sip_gateway=sip_gateway,
        worker_coordinator=worker_coordinator,
    )
