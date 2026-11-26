"""
Provider webhook route handlers for LiveKit and Exotel.
NOTE: Live provider webhooks require a publicly reachable HTTPS endpoint (APP_BASE_URL);
localhost is NOT publicly reachable by LiveKit Cloud or Exotel servers.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.webhook import WebhookAckResponse
from app.services.push_dispatcher import FcmHttpV1PushDispatcher
from app.services.webhook_service import (
    dispatch_inbound_pstn_push_if_waiting,
    process_exotel_webhook,
    process_livekit_webhook,
    stop_worker_if_terminal,
)
from app.services.worker_manager import WorkerCoordinator, get_worker_coordinator

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


@router.post(
    "/livekit",
    response_model=WebhookAckResponse,
    status_code=status.HTTP_200_OK,
    summary="Receive LiveKit Room & SIP Webhooks",
    description="Verifies JWT Authorization signature and SHA-256 body hash before updating CallSession state.",
)
async def receive_livekit_webhook(
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
    worker_coordinator: WorkerCoordinator = Depends(get_worker_coordinator),
) -> WebhookAckResponse:
    raw_bytes = await request.body()
    raw_body = raw_bytes.decode("utf-8")
    ack = process_livekit_webhook(
        raw_body=raw_body,
        authorization=authorization,
        db=db,
        settings=settings,
    )
    if ack.status == "processed":
        await stop_worker_if_terminal(db, ack.call_id, worker_coordinator=worker_coordinator)
        if ack.call_id is not None and "bootstrapped" in (ack.detail or "").lower():
            await dispatch_inbound_pstn_push_if_waiting(
                db,
                ack.call_id,
                settings=settings,
                push_dispatcher=FcmHttpV1PushDispatcher(settings=settings),
            )
    return ack


@router.post(
    "/exotel",
    response_model=WebhookAckResponse,
    status_code=status.HTTP_200_OK,
    summary="Receive Exotel Telephony Status Callbacks",
    description="Verifies configured shared token and HTTPS transport; processes callbacks idempotently.",
)
async def receive_exotel_webhook(
    request: Request,
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> WebhookAckResponse:
    raw_bytes = await request.body()
    return process_exotel_webhook(
        request=request,
        raw_bytes=raw_bytes,
        db=db,
        settings=settings,
    )
