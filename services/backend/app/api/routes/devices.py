"""
Device registration and profile route handlers.
Implements Document 05 specifications with strict device authentication and ownership checks.
"""

import hashlib
import logging
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import (
    create_device_token,
    encrypt_push_token,
    extract_bearer_token,
    find_dev_device_by_installation_id,
    find_dev_device_by_invite_code,
    generate_invite_code,
    get_current_device,
    get_device_secret,
    register_dev_device,
    verify_device_token,
)
from app.db.session import get_db
from app.models.device import AppDevice, DevicePushToken, UserPreference
from app.schemas.device import (
    DeviceRegisterRequest,
    DeviceResponse,
    InviteCodeRotateResponse,
    PushTokenRegisterRequest,
    PushTokenResponse,
)

logger = logging.getLogger("talkbridge.devices")
router = APIRouter(prefix="/devices", tags=["Devices"])


def _generate_unique_invite_code(db: Session | None) -> str:
    """Generates a unique TB-XXXX-XXXX invite code against DB or dev registry."""
    for _ in range(10):
        candidate = generate_invite_code()
        if db is None:
            if find_dev_device_by_invite_code(candidate) is None:
                return candidate
        else:
            exists = db.scalars(select(AppDevice.id).where(AppDevice.invite_code == candidate)).first()
            if exists is None:
                return candidate
    return generate_invite_code()


@router.post(
    "/register",
    response_model=DeviceResponse,
    status_code=status.HTTP_200_OK,
    summary="Register Application Device",
    description="Registers a new installation ID or securely updates an existing verified device.",
)
def register_device(
    payload: DeviceRegisterRequest,
    authorization: str | None = Header(None),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DeviceResponse:
    """
    Registers an anonymous installation.
    - Initial registration of a new installation ID is permitted without credential proof.
    - Subsequent registration / re-enrollment of an existing installation ID strictly requires
      the device's existing valid credential proof (Bearer token) to prevent credential theft.
    - In-memory fallback is restricted strictly to local development mode.
    """
    try:
        secret = get_device_secret(settings)
    except RuntimeError as err:
        logger.error("Device auth configuration failure: %s", err)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Device authentication service is not properly configured",
        ) from err

    # Offline / in-memory fallback: strictly development-only
    if db is None:
        if not (settings.ENVIRONMENT == "development" and settings.ALLOW_OFFLINE_MOCK_REGISTRATION):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Persistent database storage required for device registration",
            )
        logger.warning(
            "Database not configured; generating development-only in-memory profile for installation_id=%s",
            payload.installation_id,
        )
        now = datetime.now(UTC)
        existing_dev = find_dev_device_by_installation_id(payload.installation_id)
        if existing_dev is not None:
            bearer = extract_bearer_token(authorization)
            if not bearer:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Subsequent registration for an existing installation ID requires device credential proof",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            token_payload = verify_device_token(bearer, secret)
            if (
                not token_payload
                or token_payload.get("did") != str(existing_dev.id)
                or token_payload.get("iid") != existing_dev.installation_id
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Invalid or mismatched device credential for existing installation",
                )
            existing_dev.last_seen_at = now
            if payload.display_name is not None:
                existing_dev.display_name = payload.display_name
            if payload.phone_e164 is not None:
                existing_dev.phone_e164 = payload.phone_e164
            if not existing_dev.invite_code:
                existing_dev.invite_code = _generate_unique_invite_code(None)
            target_dev = existing_dev
        else:
            mock_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"talkbridge:{payload.installation_id}")
            target_dev = AppDevice(
                id=mock_id,
                installation_id=payload.installation_id,
                phone_e164=payload.phone_e164,
                assigned_did_e164=None,
                display_name=payload.display_name,
                invite_code=_generate_unique_invite_code(None),
                status="active",
                created_at=now,
                last_seen_at=now,
            )
            register_dev_device(target_dev)

        token = create_device_token(target_dev.id, target_dev.installation_id, secret)
        return DeviceResponse(
            id=target_dev.id,
            installation_id=target_dev.installation_id,
            phone_e164=target_dev.phone_e164,
            assigned_did_e164=target_dev.assigned_did_e164,
            display_name=target_dev.display_name,
            invite_code=target_dev.invite_code,
            status="active",
            created_at=target_dev.created_at or now,
            last_seen_at=target_dev.last_seen_at or now,
            device_token=token,
        )

    # Real database registration path
    try:
        stmt = select(AppDevice).where(AppDevice.installation_id == payload.installation_id)
        existing = db.scalars(stmt).first()
        now = datetime.now(UTC)

        if existing:
            # Re-registration of an existing device MUST provide existing credential proof
            bearer = extract_bearer_token(authorization)
            if not bearer:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Subsequent registration for an existing installation ID requires device credential proof",
                    headers={"WWW-Authenticate": "Bearer"},
                )

            token_payload = verify_device_token(bearer, secret)
            if (
                not token_payload
                or token_payload.get("did") != str(existing.id)
                or token_payload.get("iid") != existing.installation_id
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Invalid or mismatched device credential for existing installation",
                )

            if existing.status != "active":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Device access has been disabled",
                )

            # Authorized update
            existing.last_seen_at = now
            if payload.display_name is not None:
                existing.display_name = payload.display_name
            if payload.phone_e164 is not None:
                existing.phone_e164 = payload.phone_e164
            if not existing.invite_code:
                existing.invite_code = _generate_unique_invite_code(db)

            # Update push token if provided
            if payload.fcm_token:
                token_hash = hashlib.sha256(payload.fcm_token.encode("utf-8")).hexdigest()
                token_ciphertext = encrypt_push_token(payload.fcm_token, secret)
                push_stmt = select(DevicePushToken).where(
                    DevicePushToken.device_id == existing.id,
                    DevicePushToken.provider == "fcm",
                )
                existing_push = db.scalars(push_stmt).first()
                if existing_push:
                    existing_push.token_hash = token_hash
                    existing_push.token_ciphertext = token_ciphertext
                    existing_push.updated_at = now
                    existing_push.active = True
                else:
                    db.add(
                        DevicePushToken(
                            device_id=existing.id,
                            provider="fcm",
                            token_hash=token_hash,
                            token_ciphertext=token_ciphertext,
                            active=True,
                        )
                    )

            db.commit()
            db.refresh(existing)
            target_device = existing
        else:
            # Create new device on initial registration
            new_device = AppDevice(
                installation_id=payload.installation_id,
                phone_e164=payload.phone_e164,
                display_name=payload.display_name,
                invite_code=_generate_unique_invite_code(db),
                status="active",
                created_at=now,
                last_seen_at=now,
            )
            db.add(new_device)
            db.flush()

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
                token_hash = hashlib.sha256(payload.fcm_token.encode("utf-8")).hexdigest()
                token_ciphertext = encrypt_push_token(payload.fcm_token, secret)
                db.add(
                    DevicePushToken(
                        device_id=new_device.id,
                        provider="fcm",
                        token_hash=token_hash,
                        token_ciphertext=token_ciphertext,
                        active=True,
                    )
                )

            db.commit()
            db.refresh(new_device)
            target_device = new_device

        token = create_device_token(target_device.id, target_device.installation_id, secret)

        response = DeviceResponse.model_validate(target_device)
        response.device_token = token
        return response

    except HTTPException:
        db.rollback()
        raise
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
    description="Retrieves authenticated device profile. Enforces strict ownership checks.",
)
def get_device(
    device_id: uuid.UUID,
    current_device: AppDevice = Depends(get_current_device),
) -> DeviceResponse:
    """
    Fetches device profile by ID.
    Strictly verifies that the caller owns the device profile requested.
    Rejects cross-device access with HTTP 403 Forbidden.
    """
    if current_device.id != device_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Cannot access another device's profile",
        )

    return DeviceResponse.model_validate(current_device)


@router.post(
    "/{device_id}/invite-code/rotate",
    response_model=InviteCodeRotateResponse,
    status_code=status.HTTP_200_OK,
    summary="Rotate Shareable Invite Code",
    description="Generates a fresh non-guessable TB-XXXX-XXXX shareable invite code for the owning device.",
)
def rotate_invite_code(
    device_id: uuid.UUID,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InviteCodeRotateResponse:
    if current_device.id != device_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Cannot rotate invite code for another device",
        )

    new_code = _generate_unique_invite_code(db)
    if db is None:
        if not (settings.ENVIRONMENT == "development" and settings.ALLOW_OFFLINE_MOCK_REGISTRATION):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database unavailable for invite code rotation",
            )
        current_device.invite_code = new_code
        register_dev_device(current_device)
        return InviteCodeRotateResponse(device_id=current_device.id, invite_code=new_code)

    current_device.invite_code = new_code
    db.commit()
    db.refresh(current_device)
    return InviteCodeRotateResponse(device_id=current_device.id, invite_code=new_code)


@router.post(
    "/{device_id}/push-token",
    response_model=PushTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Register Device Push Token",
    description="Registers or updates an authenticated device FCM push token with SHA-256 indexing and encryption.",
)
def register_push_token(
    device_id: uuid.UUID,
    payload: PushTokenRegisterRequest,
    current_device: AppDevice = Depends(get_current_device),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PushTokenResponse:
    """
    Registers an FCM push token for an authenticated device.
    - Requires Bearer token authentication matching the requested device_id.
    - Computes a deterministic SHA-256 token_hash for lookup and duplicate detection.
    - Stores the encrypted token_ciphertext using authenticated Fernet cipher.
    - Never leaks or logs plaintext tokens.
    """
    if current_device.id != device_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Cannot register push token for another device",
        )

    secret = get_device_secret(settings)
    token_hash = hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    token_ciphertext = encrypt_push_token(payload.token, secret)
    now = datetime.now(UTC)

    if db is None:
        if not (settings.ENVIRONMENT == "development" and settings.ALLOW_OFFLINE_MOCK_REGISTRATION):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database required for push token registration",
            )
        return PushTokenResponse(
            device_id=current_device.id,
            provider=payload.provider,
            token_hash=token_hash,
            active=True,
            updated_at=now,
        )

    stmt = select(DevicePushToken).where(
        DevicePushToken.device_id == current_device.id,
        DevicePushToken.provider == payload.provider,
    )
    existing = db.scalars(stmt).first()
    if existing:
        existing.token_hash = token_hash
        existing.token_ciphertext = token_ciphertext
        existing.active = True
        existing.updated_at = now
        target_token = existing
    else:
        new_token = DevicePushToken(
            device_id=current_device.id,
            provider=payload.provider,
            token_hash=token_hash,
            token_ciphertext=token_ciphertext,
            active=True,
            updated_at=now,
        )
        db.add(new_token)
        target_token = new_token

    db.commit()
    db.refresh(target_token)
    return PushTokenResponse.model_validate(target_token)
