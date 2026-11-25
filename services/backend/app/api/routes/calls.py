"""
Call management and LiveKit room token route handlers.
Implements Document 05 specifications with strict device ownership verification.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import get_current_device, get_device_secret
from app.db.session import get_db
from app.models.call import CallSession
from app.models.device import AppDevice
from app.schemas.call import CallTokenRequest, CallTokenResponse
from app.services.livekit_service import generate_app_room_token

logger = logging.getLogger("talkbridge.calls")
router = APIRouter(prefix="/calls", tags=["Calls"])


# In-memory session store for development when DB is unconfigured
_dev_sessions: dict[str, CallSession] = {}


def register_dev_call_session(session: CallSession) -> None:
    """Helper for testing or development when database is unconfigured."""
    _dev_sessions[str(session.id)] = session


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
    - Strictly checks that the requested call_session_id exists (404 if not found).
    - Strictly checks that the requested call_session_id belongs to current_device.id (403 if cross-device).
    - Checks that the session has not already terminated (410 Gone).
    - Strictly scopes the token to the isolated App room (tb-call-{session_id}-app).
    - Never issues credentials for the PSTN room or administrative functions.
    """
    session_id_str = str(payload.call_session_id)
    session: CallSession | None = None

    # Verify session existence and ownership
    if db is not None:
        stmt = select(CallSession).where(CallSession.id == payload.call_session_id)
        session = db.scalars(stmt).first()

    # In development mode, check dev session store if not found in db
    if session is None and settings.ENVIRONMENT == "development":
        session = _dev_sessions.get(session_id_str)

    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Call session '{session_id_str}' not found",
        )

    if str(session.device_id) != str(current_device.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Cannot access token for a call belonging to another device",
        )

    # Check terminal state
    if session.status in ("ended", "failed", "cancelled", "completed"):
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail=f"Call session '{session_id_str}' has already terminated ({session.status})",
        )

    # Resolve LiveKit credentials
    livekit_url = settings.LIVEKIT_URL or "wss://livekit.talkbridge.internal"
    api_key = settings.LIVEKIT_API_KEY
    api_secret = settings.LIVEKIT_API_SECRET

    if not api_key or not api_secret:
        if settings.is_production:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="LiveKit media service credentials are not configured",
            )
        # Use development fallback credentials (32-byte secret for RFC 7518 compliance)
        api_key = "talkbridge-dev-key"
        api_secret = get_device_secret(settings)

    try:
        room_name, token = generate_app_room_token(
            api_key=api_key,
            api_secret=api_secret,
            session_id=payload.call_session_id,
            device_id=current_device.id,
            display_name=current_device.display_name,
        )
        return CallTokenResponse(
            server_url=livekit_url,
            room_name=room_name,
            token=token,
            expires_in=900,
        )
    except Exception as exc:
        logger.exception("Failed to generate LiveKit token: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate media room token",
        ) from exc
