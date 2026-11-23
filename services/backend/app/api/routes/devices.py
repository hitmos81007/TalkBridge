"""
Device registration and profile route handlers.
Implements Document 05 specifications for client installation identity.
"""

import hashlib
import hmac
import logging
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.device import AppDevice, DevicePushToken, UserPreference
from app.schemas.device import DeviceRegisterRequest, DeviceResponse

logger = logging.getLogger("talkbridge.devices")
router = APIRouter(prefix="/devices", tags=["Devices"])


def _generate_device_token(device_id: uuid.UUID, installation_id: str, secret: str) -> str:
    """Generates an HMAC-based short-lived device credential."""
    data = f"{device_id}:{installation_id}"
    digest = hmac.new(secret.encode(), data.encode(), hashlib.sha256).hexdigest()[:32]
    return f"tb_dev_{device_id.hex[:12]}_{digest}"


@router.post(
    "/register",
    response_model=DeviceResponse,
    status_code=status.HTTP_200_OK,
    summary="Register Application Device",
    description="Registers or updates an anonymous client application installation ID.",
)
def register_device(
    payload: DeviceRegisterRequest,
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DeviceResponse:
    """
    Idempotently registers an app installation.
    Uses random installation IDs without hardware fingerprinting.
    Returns canonical device ID and device credential.
    """
    secret = settings.LIVEKIT_API_SECRET or "talkbridge-dev-secret-key-change-in-production"

    # Fallback for offline / database-not-configured development
    if db is None:
        logger.warning(
            "Database not configured; generating in-memory device profile for installation_id=%s",
            payload.installation_id,
        )
        mock_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"talkbridge:{payload.installation_id}")
        token = _generate_device_token(mock_id, payload.installation_id, secret)
        now = datetime.now(UTC)
        return DeviceResponse(
            id=mock_id,
            installation_id=payload.installation_id,
            phone_e164=payload.phone_e164,
            assigned_did_e164=None,
            display_name=payload.display_name,
            status="active",
            created_at=now,
            last_seen_at=now,
            device_token=token,
        )

    # Real database registration path
    try:
        stmt = select(AppDevice).where(AppDevice.installation_id == payload.installation_id)
        existing = db.scalars(stmt).first()

        now = datetime.now(UTC)

        if existing:
            # Idempotent update
            existing.last_seen_at = now
            if payload.display_name is not None:
                existing.display_name = payload.display_name
            if payload.phone_e164 is not None:
                existing.phone_e164 = payload.phone_e164

            # Update push token if provided
            if payload.fcm_token:
                token_hash = hashlib.sha256(payload.fcm_token.encode()).hexdigest()
                push_stmt = select(DevicePushToken).where(
                    DevicePushToken.device_id == existing.id,
                    DevicePushToken.provider == "fcm",
                )
                existing_push = db.scalars(push_stmt).first()
                if existing_push:
                    existing_push.token_hash = token_hash
                    existing_push.updated_at = now
                    existing_push.active = True
                else:
                    db.add(
                        DevicePushToken(
                            device_id=existing.id,
                            provider="fcm",
                            token_hash=token_hash,
                            active=True,
                        )
                    )

            db.commit()
            db.refresh(existing)
            target_device = existing
        else:
            # Create new device
            new_device = AppDevice(
                installation_id=payload.installation_id,
                phone_e164=payload.phone_e164,
                display_name=payload.display_name,
                status="active",
                created_at=now,
                last_seen_at=now,
            )
            db.add(new_device)
            db.flush()  # assign new_device.id

            # Create default user preference for this device
            db.add(
                UserPreference(
                    device_id=new_device.id,
                    my_language="ta-IN",
                    other_language="te-IN",
                )
            )

            # Store push token if provided
            if payload.fcm_token:
                token_hash = hashlib.sha256(payload.fcm_token.encode()).hexdigest()
                db.add(
                    DevicePushToken(
                        device_id=new_device.id,
                        provider="fcm",
                        token_hash=token_hash,
                        active=True,
                    )
                )

            db.commit()
            db.refresh(new_device)
            target_device = new_device

        token = _generate_device_token(target_device.id, target_device.installation_id, secret)

        response = DeviceResponse.model_validate(target_device)
        response.device_token = token
        return response

    except Exception as exc:
        db.rollback()
        logger.exception("Failed to register device: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database operation failed during device registration",
        ) from exc


@router.get(
    "/{device_id}",
    response_model=DeviceResponse,
    summary="Get Device Profile",
    description="Retrieves public device profile by canonical device UUID.",
)
def get_device(
    device_id: uuid.UUID,
    db: Session | None = Depends(get_db),
) -> DeviceResponse:
    """Fetches device profile by ID."""
    if db is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")

    device = db.get(AppDevice, device_id)
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")

    return DeviceResponse.model_validate(device)
