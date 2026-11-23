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

    # Exotel Telephony (Future Roadmap Milestone 4)
    EXOTEL_ACCOUNT_SID: str | None = None
    EXOTEL_API_KEY: str | None = None
    EXOTEL_API_TOKEN: str | None = None
    EXOTEL_SUB_DOMAIN: str | None = None
    EXOTEL_DID_E164: str | None = None

    # Firebase Cloud Messaging (Future Roadmap Milestone 8)
    FIREBASE_PROJECT_ID: str | None = None
    FCM_SERVICE_ACCOUNT_JSON: str | None = None

    # Device Security & Authentication
    DEVICE_AUTH_SECRET: str | None = None
    ALLOW_OFFLINE_MOCK_REGISTRATION: bool = True

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"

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
            "FCM_SERVICE_ACCOUNT_JSON",
            "DEVICE_AUTH_SECRET",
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
