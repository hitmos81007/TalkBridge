"""
Cryptographic security and authentication primitives for TalkBridge backend.
Implements device credential issuance, verification, and request authorization.
"""

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
import uuid
from typing import Any

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.device import AppDevice

logger = logging.getLogger("talkbridge.security")

DEFAULT_DEV_SECRET = "talkbridge-development-device-auth-secret-key-32b-minimum"
DEFAULT_DEV_WORKER_SECRET = "talkbridge-development-worker-control-secret-32b-minimum"
TOKEN_VALIDITY_SECONDS = 30 * 24 * 3600  # 30 days
WORKER_TOKEN_VALIDITY_SECONDS = 3600  # 1 hour session-scoped worker credential
INVITE_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"

# Development-only in-memory device registry (active only when PostgreSQL DB is unconfigured)
_dev_devices_by_id: dict[str, AppDevice] = {}


def generate_invite_code() -> str:
    """Generates a short, non-guessable shareable invite code (TB-XXXX-XXXX) without ambiguous chars."""
    p1 = "".join(secrets.choice(INVITE_CODE_ALPHABET) for _ in range(4))
    p2 = "".join(secrets.choice(INVITE_CODE_ALPHABET) for _ in range(4))
    return f"TB-{p1}-{p2}"


def normalize_invite_code(code: str) -> str:
    """Normalizes a shareable invite code for comparison (trimmed uppercase)."""
    return code.strip().upper()


def clear_dev_devices() -> None:
    """Clears in-memory dev device registry (for unit tests)."""
    _dev_devices_by_id.clear()


def register_dev_device(device: AppDevice) -> AppDevice:
    """Stores or updates a device in the development-only in-memory registry."""
    _dev_devices_by_id[str(device.id)] = device
    return device


def find_dev_device_by_installation_id(installation_id: str) -> AppDevice | None:
    for dev in _dev_devices_by_id.values():
        if dev.installation_id == installation_id:
            return dev
    return None


def find_dev_device_by_invite_code(invite_code: str) -> AppDevice | None:
    normalized = normalize_invite_code(invite_code)
    for dev in _dev_devices_by_id.values():
        if dev.invite_code and normalize_invite_code(dev.invite_code) == normalized:
            return dev
    return None


def get_dev_device_by_id(device_id: uuid.UUID | str) -> AppDevice | None:
    return _dev_devices_by_id.get(str(device_id))


def get_device_secret(settings: Settings) -> str:
    """
    Retrieves the authoritative device signing secret.
    In production, raises an error if an insecure or missing secret is detected.
    """
    secret = settings.DEVICE_AUTH_SECRET
    if not secret:
        if settings.is_production:
            raise RuntimeError("DEVICE_AUTH_SECRET must be configured in production environments")
        return DEFAULT_DEV_SECRET

    if settings.is_production and len(secret) < 32:
        raise RuntimeError("DEVICE_AUTH_SECRET must be at least 32 characters in production")

    return secret


def get_worker_secret(settings: Settings) -> str:
    """
    Retrieves the dedicated worker control signing secret.
    Strictly isolated from DEVICE_AUTH_SECRET so device credentials never grant worker control.
    """
    secret = settings.WORKER_AUTH_SECRET
    if not secret:
        if settings.is_production:
            raise RuntimeError("WORKER_AUTH_SECRET must be configured in production environments")
        return DEFAULT_DEV_WORKER_SECRET

    if settings.is_production and len(secret) < 32:
        raise RuntimeError("WORKER_AUTH_SECRET must be at least 32 characters in production")

    return secret


def create_worker_session_token(
    call_id: uuid.UUID,
    worker_secret: str,
    ttl_seconds: int = WORKER_TOKEN_VALIDITY_SECONDS,
) -> str:
    """
    Issues a session-scoped HMAC-SHA256 credential bound strictly to ONE CallSession ID.
    Format: tb_wrk.<base64url_payload>.<hmac_hex>
    """
    now = int(time.time())
    payload = {
        "sub": "worker",
        "cid": str(call_id),
        "jti": uuid.uuid4().hex,
        "iat": now,
        "exp": now + ttl_seconds,
    }
    payload_json = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_json).decode("utf-8").rstrip("=")
    digest = hmac.new(worker_secret.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"tb_wrk.{payload_b64}.{digest}"


def verify_worker_session_token(
    token: str,
    expected_call_id: uuid.UUID,
    worker_secret: str,
) -> dict[str, Any] | None:
    """
    Verifies a session-scoped tb_wrk token's signature, expiration, and exact call_id binding.
    Prevents stolen/stale worker tokens from mutating unrelated CallSessions.
    """
    if not token or not token.startswith("tb_wrk."):
        return None
    parts = token.split(".")
    if len(parts) != 3:
        return None
    _, payload_b64, signature = parts
    expected_digest = hmac.new(worker_secret.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected_digest):
        return None
    try:
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("utf-8")))
    except Exception:
        return None
    exp = payload.get("exp")
    if exp is None or not isinstance(exp, (int, float)) or time.time() > exp:
        return None
    if payload.get("sub") != "worker" or payload.get("cid") != str(expected_call_id):
        return None
    return payload


def create_device_token(
    device_id: uuid.UUID,
    installation_id: str,
    secret: str,
    expires_in: int = TOKEN_VALIDITY_SECONDS,
) -> str:
    """
    Issues a cryptographically signed device bearer credential.
    Format: tb_dev.<base64url_payload>.<hmac_hex>
    """
    now = int(time.time())
    payload = {
        "did": str(device_id),
        "iid": installation_id,
        "iat": now,
        "exp": now + expires_in,
    }
    payload_json = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_json).decode("utf-8").rstrip("=")

    digest = hmac.new(secret.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"tb_dev.{payload_b64}.{digest}"


def verify_device_token(token: str, secret: str) -> dict[str, Any] | None:
    """
    Validates a device token's structure, HMAC signature, and expiration.
    Returns the parsed payload dict on success, or None on verification failure.
    """
    if not token or not token.startswith("tb_dev."):
        return None

    parts = token.split(".")
    if len(parts) != 3:
        return None

    _, payload_b64, signature = parts

    # Recompute and compare signature using constant-time comparison
    expected_digest = hmac.new(secret.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(signature, expected_digest):
        return None

    # Decode payload
    try:
        # Add padding back if necessary
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload_json = base64.urlsafe_b64decode(padded.encode("utf-8"))
        payload = json.loads(payload_json)
    except Exception:
        return None

    # Verify expiration
    exp = payload.get("exp")
    if exp is None or not isinstance(exp, (int, float)) or time.time() > exp:
        return None

    return payload


def extract_bearer_token(authorization: str | None) -> str | None:
    """Extracts raw token from 'Bearer <token>' header string."""
    if not authorization:
        return None
    parts = authorization.strip().split()
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1]
    return None


def get_current_device(
    authorization: str | None = Header(None),
    db: Session | None = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AppDevice:
    """
    FastAPI dependency enforcing valid device credential authentication.
    Rejects missing, malformed, or invalid tokens with HTTP 401.
    Rejects disabled devices with HTTP 403.
    """
    token = extract_bearer_token(authorization)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Device authentication credential required (Bearer token)",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        secret = get_device_secret(settings)
    except RuntimeError as err:
        logger.error("Device auth configuration failure: %s", err)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Device authentication service not properly configured",
        ) from err

    payload = verify_device_token(token, secret)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid, expired, or corrupted device authentication credential",
            headers={"WWW-Authenticate": "Bearer"},
        )

    device_uuid_str = payload.get("did")
    installation_id = payload.get("iid")

    try:
        device_uuid = uuid.UUID(device_uuid_str)
    except (ValueError, TypeError) as err:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed device credential identifier",
            headers={"WWW-Authenticate": "Bearer"},
        ) from err

    if db is None:
        if not (settings.ENVIRONMENT == "development" and settings.ALLOW_OFFLINE_MOCK_REGISTRATION):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database unavailable for device verification",
            )
        existing_dev = _dev_devices_by_id.get(str(device_uuid))
        if existing_dev is not None and existing_dev.installation_id == installation_id:
            if existing_dev.status != "active":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Device access has been disabled",
                )
            return existing_dev
        # Mock offline representation for development only
        return AppDevice(
            id=device_uuid,
            installation_id=installation_id,
            status="active",
        )

    device = db.get(AppDevice, device_uuid)
    if not device or device.installation_id != installation_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Device identity not recognized or installation mismatch",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if device.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Device access has been disabled",
        )

    return device


def get_fernet_cipher(secret: str):
    """Derives a deterministic 32-byte Fernet cipher key from the application secret."""
    from cryptography.fernet import Fernet

    derived_key = hashlib.sha256(secret.encode("utf-8")).digest()
    fernet_key = base64.urlsafe_b64encode(derived_key)
    return Fernet(fernet_key)


def encrypt_push_token(raw_token: str, secret: str) -> str:
    """Encrypts raw push token using authenticated AES Fernet encryption."""
    cipher = get_fernet_cipher(secret)
    return cipher.encrypt(raw_token.encode("utf-8")).decode("utf-8")


def decrypt_push_token(ciphertext: str, secret: str) -> str:
    """Decrypts ciphertext push token using authenticated AES Fernet encryption."""
    cipher = get_fernet_cipher(secret)
    return cipher.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
