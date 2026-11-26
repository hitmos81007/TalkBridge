"""
Worker configuration and isolated room token helpers.
Enforces strict two-room naming and never exposes API secrets in logs.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from datetime import timedelta

from dotenv import load_dotenv
from livekit import api

load_dotenv()


def get_app_room_name(session_id: uuid.UUID) -> str:
    return f"tb-call-{session_id}-app"


def get_pstn_room_name(session_id: uuid.UUID) -> str:
    return f"tb-call-{session_id}-pstn"


def validate_isolated_room_pair(app_room_name: str, pstn_room_name: str) -> None:
    """Enforces the critical two-room isolation invariant."""
    if not app_room_name.startswith("tb-call-") or not app_room_name.endswith("-app"):
        raise ValueError(f"Invalid app room name '{app_room_name}'")
    if not pstn_room_name.startswith("tb-call-") or not pstn_room_name.endswith("-pstn"):
        raise ValueError(f"Invalid pstn room name '{pstn_room_name}'")
    app_prefix = app_room_name[: -len("-app")]
    pstn_prefix = pstn_room_name[: -len("-pstn")]
    if app_prefix != pstn_prefix or app_room_name == pstn_room_name:
        raise ValueError("App room and PSTN room must belong to the same session and remain distinct")


def mint_worker_room_token(
    *,
    api_key: str,
    api_secret: str,
    room_name: str,
    worker_identity: str,
    ttl_seconds: int = 900,
) -> str:
    """Mints a short-lived least-privilege token for ONE isolated room."""
    if not room_name.startswith("tb-call-") or not (room_name.endswith("-app") or room_name.endswith("-pstn")):
        raise ValueError(f"Security violation: Worker cannot join non-canonical room '{room_name}'")

    grants = api.VideoGrants(
        room_join=True,
        room=room_name,
        can_publish=True,
        can_subscribe=True,
        can_publish_data=room_name.endswith("-app"),
    )
    return (
        api.AccessToken(api_key, api_secret)
        .with_identity(worker_identity)
        .with_name("TalkBridge-Bridge-Worker")
        .with_grants(grants)
        .with_ttl(timedelta(seconds=ttl_seconds))
        .to_jwt()
    )


@dataclass(frozen=True)
class WorkerSettings:
    """Configuration for the TalkBridge isolated media bridge worker."""

    livekit_url: str | None = None
    livekit_api_key: str | None = None
    livekit_api_secret: str | None = None
    sarvam_api_key: str | None = None
    sample_rate: int = 48000
    num_channels: int = 1
    frame_duration_ms: int = 20
    max_queue_frames: int = 50

    @classmethod
    def from_env(cls) -> WorkerSettings:
        return cls(
            livekit_url=os.environ.get("LIVEKIT_URL") or None,
            livekit_api_key=os.environ.get("LIVEKIT_API_KEY") or None,
            livekit_api_secret=os.environ.get("LIVEKIT_API_SECRET") or None,
            sarvam_api_key=os.environ.get("SARVAM_API_KEY") or None,
        )

    @property
    def is_livekit_configured(self) -> bool:
        return bool(self.livekit_url and self.livekit_api_key and self.livekit_api_secret)

    @property
    def is_sarvam_configured(self) -> bool:
        return bool(self.sarvam_api_key)

    def safe_summary(self) -> dict[str, object]:
        return {
            "livekit_url_configured": bool(self.livekit_url),
            "livekit_api_key_configured": bool(self.livekit_api_key),
            "livekit_api_secret_configured": bool(self.livekit_api_secret),
            "sarvam_api_key_configured": bool(self.sarvam_api_key),
            "sample_rate": self.sample_rate,
            "num_channels": self.num_channels,
            "frame_duration_ms": self.frame_duration_ms,
        }
