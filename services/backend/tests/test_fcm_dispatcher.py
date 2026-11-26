"""
Unit tests for Checkpoint 8: actual server-side FCM HTTP v1 push dispatch,
token_ciphertext encryption on /v1/devices/register, transient retry,
UNREGISTERED token deactivation, and honest CONFIGURATION_BLOCKED reporting.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.security import decrypt_push_token, encrypt_push_token
from app.db.session import get_db
from app.main import app
from app.models.device import DevicePushToken
from app.services.push_dispatcher import FcmHttpV1PushDispatcher, IncomingCallSignal


def _generate_test_service_account_json(project_id: str = "talkbridge-test-proj") -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    return json.dumps(
        {
            "type": "service_account",
            "project_id": project_id,
            "private_key_id": "test-kid-1",
            "private_key": pem,
            "client_email": f"firebase-adminsdk@{project_id}.iam.gserviceaccount.com",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    )


def _sample_signal(recipient_id: uuid.UUID) -> IncomingCallSignal:
    return IncomingCallSignal(
        recipient_device_id=recipient_id,
        call_id=uuid.uuid4(),
        invitation_id=uuid.uuid4(),
        call_type="internet",
        caller_label="Caller A",
        my_language="ta-IN",
        other_language="te-IN",
        expires_at=datetime.now(UTC) + timedelta(seconds=30),
    )


async def test_fcm_dispatcher_reports_configuration_blocked_without_credentials():
    settings = Settings(
        ENVIRONMENT="development",
        DEVICE_AUTH_SECRET="dev-secret-at-least-32-chars-long-ok",
        FIREBASE_PROJECT_ID=None,
        FCM_SERVICE_ACCOUNT_JSON=None,
    )
    dispatcher = FcmHttpV1PushDispatcher(settings=settings)
    report = await dispatcher.dispatch_with_report(
        signal=_sample_signal(uuid.uuid4()),
        db=MagicMock(),
    )
    assert report.ok is False
    assert report.blocked_reason == "CONFIGURATION_BLOCKED"


async def test_fcm_dispatcher_sends_http_v1_and_retries_transient_503():
    secret = "test-device-secret-must-be-32-chars-minimum"
    sa_json = _generate_test_service_account_json("tb-prod-fcm")
    settings = Settings(
        ENVIRONMENT="development",
        DEVICE_AUTH_SECRET=secret,
        FIREBASE_PROJECT_ID="tb-prod-fcm",
        FCM_SERVICE_ACCOUNT_JSON=sa_json,
    )

    device_id = uuid.uuid4()
    raw_fcm = "fcm_live_device_token_secret_12345"
    row = DevicePushToken(
        id=uuid.uuid4(),
        device_id=device_id,
        provider="fcm",
        token_hash="abc",
        token_ciphertext=encrypt_push_token(raw_fcm, secret),
        active=True,
    )

    mock_db = MagicMock()
    mock_db.scalars.return_value.all.return_value = [row]

    fcm_attempts = 0
    captured_fcm_payload: dict | None = None

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal fcm_attempts, captured_fcm_payload
        if str(request.url) == "https://oauth2.googleapis.com/token":
            return httpx.Response(200, json={"access_token": "ya29.test-oauth", "expires_in": 3600})
        if str(request.url) == "https://fcm.googleapis.com/v1/projects/tb-prod-fcm/messages:send":
            fcm_attempts += 1
            captured_fcm_payload = json.loads(request.content.decode("utf-8"))
            if fcm_attempts == 1:
                return httpx.Response(503, json={"error": {"message": "Unavailable"}})
            return httpx.Response(200, json={"name": "projects/tb-prod-fcm/messages/0:123"})
        return httpx.Response(404)

    dispatcher = FcmHttpV1PushDispatcher(
        settings=settings,
        transport=httpx.MockTransport(handler),
        max_retries=1,
    )
    sig = _sample_signal(device_id)
    report = await dispatcher.dispatch_with_report(signal=sig, db=mock_db)

    assert report.ok is True
    assert report.attempted == 1
    assert report.succeeded == 1
    assert report.failed == 0
    assert report.deactivated_tokens == 0
    assert fcm_attempts == 2
    assert captured_fcm_payload is not None
    assert captured_fcm_payload["message"]["token"] == raw_fcm
    assert captured_fcm_payload["message"]["data"]["call_session_id"] == str(sig.call_id)
    assert captured_fcm_payload["message"]["android"]["priority"] == "high"
    assert row.active is True


async def test_fcm_dispatcher_deactivates_unregistered_token():
    secret = "test-device-secret-must-be-32-chars-minimum"
    sa_json = _generate_test_service_account_json("tb-prod-fcm")
    settings = Settings(
        ENVIRONMENT="development",
        DEVICE_AUTH_SECRET=secret,
        FIREBASE_PROJECT_ID="tb-prod-fcm",
        FCM_SERVICE_ACCOUNT_JSON=sa_json,
    )

    device_id = uuid.uuid4()
    row = DevicePushToken(
        id=uuid.uuid4(),
        device_id=device_id,
        provider="fcm",
        token_hash="abc",
        token_ciphertext=encrypt_push_token("stale-token", secret),
        active=True,
    )

    mock_db = MagicMock()
    mock_db.scalars.return_value.all.return_value = [row]

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://oauth2.googleapis.com/token":
            return httpx.Response(200, json={"access_token": "ya29.test-oauth", "expires_in": 3600})
        return httpx.Response(
            404,
            json={
                "error": {
                    "code": 404,
                    "message": "Requested entity was not found.",
                    "details": [{"errorCode": "UNREGISTERED"}],
                }
            },
        )

    dispatcher = FcmHttpV1PushDispatcher(
        settings=settings,
        transport=httpx.MockTransport(handler),
        max_retries=1,
    )
    report = await dispatcher.dispatch_with_report(signal=_sample_signal(device_id), db=mock_db)

    assert report.ok is False
    assert report.attempted == 1
    assert report.failed == 1
    assert report.deactivated_tokens == 1
    assert row.active is False
    mock_db.commit.assert_called_once()


def test_device_register_encrypts_fcm_token_into_token_ciphertext():
    """Verifies POST /v1/devices/register populates DevicePushToken.token_ciphertext when fcm_token is supplied."""
    secret = "test-device-secret-must-be-32-chars-minimum"
    settings = Settings(
        ENVIRONMENT="development",
        DATABASE_URL="postgresql+psycopg://fake",
        DEVICE_AUTH_SECRET=secret,
        ALLOW_OFFLINE_MOCK_REGISTRATION=False,
    )

    added_objects: list[object] = []

    def _on_add(obj: object) -> None:
        if getattr(obj, "id", None) is None and hasattr(obj, "id"):
            obj.id = uuid.uuid4()  # type: ignore[attr-defined]
        added_objects.append(obj)

    mock_db = MagicMock()
    mock_db.scalars.return_value.first.return_value = None
    mock_db.add.side_effect = _on_add

    def _override_db():
        yield mock_db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/v1/devices/register",
                json={
                    "installation_id": "inst-register-fcm-1",
                    "display_name": "Pixel Test",
                    "fcm_token": "fcm_token_on_register_xyz",
                },
            )
            assert resp.status_code == 200
    finally:
        app.dependency_overrides.clear()

    push_rows = [o for o in added_objects if isinstance(o, DevicePushToken)]
    assert len(push_rows) == 1
    assert push_rows[0].token_ciphertext is not None
    assert decrypt_push_token(push_rows[0].token_ciphertext, secret) == "fcm_token_on_register_xyz"
