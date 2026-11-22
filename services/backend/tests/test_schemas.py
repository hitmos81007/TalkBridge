"""
Unit tests for typed Pydantic API schemas and validation contracts.
Strictly verifies Document 05 contracts, language constraints, and E.164 phone validation.
"""

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.schemas.call import (
    CallSessionCreate,
    CallSessionResponse,
)
from app.schemas.device import DeviceRegisterRequest, DeviceResponse
from app.schemas.error import ErrorDetail, ErrorResponse
from app.schemas.preferences import (
    UserPreferenceBase,
    UserPreferenceResponse,
    UserPreferenceUpdate,
)

# --- Language Preference Schema Tests ---


def test_valid_language_pair_preference():
    """Verify valid Tamil -> Telugu and Telugu -> Tamil pairs."""
    pref1 = UserPreferenceBase(my_language="ta-IN", other_language="te-IN")
    assert pref1.my_language == "ta-IN"
    assert pref1.other_language == "te-IN"

    pref2 = UserPreferenceBase(my_language="te-IN", other_language="ta-IN", region_hint="coastal")
    assert pref2.my_language == "te-IN"
    assert pref2.other_language == "ta-IN"
    assert pref2.region_hint == "coastal"


def test_identical_language_pair_rejected():
    """Verify that identical source and target languages raise ValidationError."""
    with pytest.raises(ValidationError) as exc_info:
        UserPreferenceBase(my_language="ta-IN", other_language="ta-IN")
    assert "must be different" in str(exc_info.value)

    with pytest.raises(ValidationError) as exc_info:
        UserPreferenceUpdate(my_language="te-IN", other_language="te-IN")
    assert "must be different" in str(exc_info.value)


def test_unsupported_language_code_rejected():
    """Verify that languages other than ta-IN and te-IN are rejected."""
    with pytest.raises(ValidationError):
        UserPreferenceBase(my_language="en-US", other_language="te-IN")  # type: ignore

    with pytest.raises(ValidationError):
        UserPreferenceBase(my_language="ta-IN", other_language="hi-IN")  # type: ignore


def test_user_preference_response_serialization():
    """Verify serialization of UserPreferenceResponse with UUID."""
    device_id = uuid.uuid4()
    now = datetime.now(UTC)
    res = UserPreferenceResponse(
        device_id=device_id,
        my_language="ta-IN",
        other_language="te-IN",
        region_hint=None,
        updated_at=now,
    )
    data = res.model_dump()
    assert data["device_id"] == device_id
    assert data["my_language"] == "ta-IN"
    assert data["other_language"] == "te-IN"


# --- Device Registration Schema Tests ---


def test_device_register_valid_e164():
    """Verify device registration with valid E.164 phone numbers."""
    req = DeviceRegisterRequest(
        installation_id="install-uuid-12345678",
        phone_e164="+919876543210",
        display_name="Test Device",
        fcm_token="sample_fcm_token_xyz",
    )
    assert req.phone_e164 == "+919876543210"
    assert req.installation_id == "install-uuid-12345678"


def test_device_register_invalid_phone_rejected():
    """Verify rejection of non-E.164 phone numbers."""
    with pytest.raises(ValidationError) as exc_info:
        DeviceRegisterRequest(
            installation_id="install-uuid-12345678",
            phone_e164="9876543210",  # Missing leading '+'
        )
    assert "E.164 format" in str(exc_info.value)

    with pytest.raises(ValidationError):
        DeviceRegisterRequest(
            installation_id="install-uuid-12345678",
            phone_e164="+01234",  # Invalid country code start
        )


def test_device_response_serialization():
    """Verify DeviceResponse schema fields and status literals."""
    dev_id = uuid.uuid4()
    now = datetime.now(UTC)
    res = DeviceResponse(
        id=dev_id,
        installation_id="install-12345",
        phone_e164="+919876543210",
        assigned_did_e164="+918012345678",
        display_name="My Pixel",
        status="active",
        created_at=now,
        last_seen_at=now,
    )
    data = res.model_dump()
    assert data["id"] == dev_id
    assert data["status"] == "active"


# --- Call Session Schema Tests ---


def test_call_session_create_valid():
    """Verify CallSessionCreate validation with valid E.164 and language pair."""
    req = CallSessionCreate(
        destination_e164="+919876543210",
        my_language="ta-IN",
        other_language="te-IN",
    )
    assert req.destination_e164 == "+919876543210"
    assert req.my_language == "ta-IN"


def test_call_session_create_identical_languages_rejected():
    """Verify CallSessionCreate rejects identical languages."""
    with pytest.raises(ValidationError) as exc_info:
        CallSessionCreate(
            destination_e164="+919876543210",
            my_language="ta-IN",
            other_language="ta-IN",
        )
    assert "must be different" in str(exc_info.value)


def test_call_session_response_serialization():
    """Verify CallSessionResponse serialization and room name isolation."""
    call_id = uuid.uuid4()
    dev_id = uuid.uuid4()
    now = datetime.now(UTC)

    res = CallSessionResponse(
        id=call_id,
        device_id=dev_id,
        direction="outgoing",
        status="created",
        mode="passthrough",
        my_language="ta-IN",
        other_language="te-IN",
        caller_e164="+918012345678",
        callee_e164="+919876543210",
        did_e164="+918012345678",
        app_room_name=f"tb-{call_id}-app",
        pstn_room_name=f"tb-{call_id}-pstn",
        created_at=now,
    )
    data = res.model_dump()
    assert data["app_room_name"] == f"tb-{call_id}-app"
    assert data["pstn_room_name"] == f"tb-{call_id}-pstn"
    assert data["direction"] == "outgoing"


# --- Error Contract Tests ---


def test_structured_error_response_contract():
    """Verify ErrorResponse schema and serialization."""
    err = ErrorResponse(
        error=ErrorDetail(
            code="VALIDATION_ERROR",
            message="Invalid language pair specified",
            field="other_language",
        )
    )
    data = err.model_dump()
    assert data["error"]["code"] == "VALIDATION_ERROR"
    assert data["error"]["field"] == "other_language"
    assert "Invalid language" in data["error"]["message"]
