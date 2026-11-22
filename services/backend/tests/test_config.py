"""Tests for application configuration management and security defaults."""

import os
from unittest.mock import patch

from app.core.config import Settings


def test_default_settings_load_safely():
    """Test that default settings load without error and with safe values."""
    settings = Settings()
    assert settings.PROJECT_NAME == "TalkBridge API"
    assert settings.VERSION == "0.1.0"
    assert settings.ENVIRONMENT == "development"
    assert settings.HOST == "127.0.0.1"
    assert settings.PORT == 8000
    assert settings.API_V1_PREFIX == "/api/v1"


def test_missing_optional_credentials_do_not_prevent_startup():
    """
    Test that external credentials (LiveKit, Exotel, Database, Firebase)
    are strictly optional for local development and test suites.
    """
    with patch.dict(os.environ, {}, clear=True):
        settings = Settings(_env_file=None)
        assert settings.DATABASE_URL is None
        assert settings.LIVEKIT_URL is None
        assert settings.LIVEKIT_API_KEY is None
        assert settings.LIVEKIT_API_SECRET is None
        assert settings.EXOTEL_ACCOUNT_SID is None
        assert settings.EXOTEL_API_KEY is None
        assert settings.EXOTEL_API_TOKEN is None
        assert settings.FIREBASE_PROJECT_ID is None


def test_cors_origins_do_not_contain_permissive_wildcard():
    """
    Test security requirement: Do not enable permissive CORS for arbitrary origins ('*').
    """
    settings = Settings()
    assert "*" not in settings.CORS_ORIGINS
    for origin in settings.CORS_ORIGINS:
        assert origin != "*"
        assert "localhost" in origin or "127.0.0.1" in origin


def test_safe_summary_redacts_secrets():
    """Test that safe_summary masks sensitive credentials and secrets."""
    settings = Settings(
        LIVEKIT_API_KEY="test_key_abc",
        LIVEKIT_API_SECRET="test_secret_xyz",
        EXOTEL_API_KEY="test_exotel_key",
        EXOTEL_API_TOKEN="test_exotel_token",
        DATABASE_URL="postgresql://user:pass@localhost:5432/talkbridge",
    )
    summary = settings.safe_summary()
    assert summary["LIVEKIT_API_KEY"] == "***REDACTED***"
    assert summary["LIVEKIT_API_SECRET"] == "***REDACTED***"
    assert summary["EXOTEL_API_KEY"] == "***REDACTED***"
    assert summary["EXOTEL_API_TOKEN"] == "***REDACTED***"
    assert summary["DATABASE_URL"] == "***CONFIGURED***"
