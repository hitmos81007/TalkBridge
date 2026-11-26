"""
TalkBridge Backend Configuration Management.
Uses Pydantic Settings to load safe defaults and environment configurations.
"""

from functools import lru_cache
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application configuration for TalkBridge backend control plane.
    All external infrastructure credentials are safe and optional for local development.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Core Application Info
    PROJECT_NAME: str = "TalkBridge API"
    VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"
    API_V1_PREFIX: str = "/api/v1"
    HOST: str = "127.0.0.1"
    PORT: int = 8000

    # Security & CORS: Restrict to explicit local development origins; wildcard "*" is disallowed
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    # Database (PostgreSQL - Future Roadmap Hour 11)
    DATABASE_URL: str | None = None

    # LiveKit Cloud (Future Roadmap Milestone 3)
    LIVEKIT_URL: str | None = None
    LIVEKIT_API_KEY: str | None = None
    LIVEKIT_API_SECRET: str | None = None
    LIVEKIT_SIP_INBOUND_TRUNK_ID: str | None = None
    LIVEKIT_SIP_OUTBOUND_TRUNK_ID: str | None = None

    # Exotel Telephony (Sprint 4 - Hours 25-30)
    EXOTEL_ACCOUNT_SID: str | None = None
    EXOTEL_API_KEY: str | None = None
    EXOTEL_API_TOKEN: str | None = None
    EXOTEL_API_HOST: str = "api.exotel.com"
    EXOTEL_SUB_DOMAIN: str | None = None
    EXOTEL_DID_E164: str | None = None
    EXOTEL_TRUNK_SID: str | None = None
    EXOTEL_SIP_HOST: str | None = None
    EXOTEL_SIP_PORT: int = 5060
    EXOTEL_SIP_TRANSPORT: str = "tcp"
    EXOTEL_SIP_USERNAME: str | None = None
    EXOTEL_SIP_PASSWORD: str | None = None
    EXOTEL_WEBHOOK_TOKEN: str | None = None

    # Calling Policy & Limits
    APP_BASE_URL: str | None = None
    DEMO_ALLOWED_DESTINATIONS: str = ""
    INBOUND_RING_TIMEOUT_SECONDS: int = 30
    CALL_MAX_DURATION_SECONDS: int = 600
    CALL_OUTGOING_RATE_LIMIT_PER_MINUTE: int = 5

    # Firebase Cloud Messaging (Future Roadmap Milestone 8)
    FIREBASE_PROJECT_ID: str | None = None
    FCM_SERVICE_ACCOUNT_JSON: str | None = None

    # Device Security & Authentication
    DEVICE_AUTH_SECRET: str | None = None
    WORKER_AUTH_SECRET: str | None = None
    ALLOW_OFFLINE_MOCK_REGISTRATION: bool = True
    ENABLE_LOCAL_WORKER_SPAWN: bool = True
    WORKER_STARTUP_TIMEOUT_SECONDS: float = 15.0

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"

    def allowed_destinations_list(self) -> list[str]:
        """Returns normalized E.164 numbers allowed for demo outbound dialing."""
        return [item.strip() for item in self.DEMO_ALLOWED_DESTINATIONS.split(",") if item.strip()]

    def safe_summary(self) -> dict[str, Any]:
        """
        Returns a sanitized dictionary of settings suitable for logging,
        with all secret/credential values masked.
        """
        secret_keys = {
            "LIVEKIT_API_KEY",
            "LIVEKIT_API_SECRET",
            "EXOTEL_API_KEY",
            "EXOTEL_API_TOKEN",
            "EXOTEL_SIP_PASSWORD",
            "EXOTEL_WEBHOOK_TOKEN",
            "FCM_SERVICE_ACCOUNT_JSON",
            "DEVICE_AUTH_SECRET",
            "WORKER_AUTH_SECRET",
        }
        summary: dict[str, Any] = {}
        for key, value in self.model_dump().items():
            if key in secret_keys:
                summary[key] = "***REDACTED***" if value else None
            elif key == "DATABASE_URL" and value:
                summary[key] = "***CONFIGURED***"
            else:
                summary[key] = value
        return summary


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton for dependency injection and testing."""
    return Settings()
