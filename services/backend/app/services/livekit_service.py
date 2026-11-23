"""
LiveKit Cloud real-time media and room token service.
Enforces strict room isolation between App client and PSTN gateway per Document 02 & Document 05.
"""

import logging
import uuid
from datetime import timedelta

from livekit import api

logger = logging.getLogger("talkbridge.livekit")

DEFAULT_TOKEN_TTL = timedelta(minutes=15)  # 900 seconds short-lived token


def get_app_room_name(session_id: uuid.UUID) -> str:
    """Returns canonical isolated room name for mobile application client."""
    return f"tb-call-{session_id}-app"


def get_pstn_room_name(session_id: uuid.UUID) -> str:
    """Returns canonical isolated room name for PSTN SIP trunk / telephony gateway."""
    return f"tb-call-{session_id}-pstn"


def generate_app_room_token(
    api_key: str,
    api_secret: str,
    session_id: uuid.UUID,
    device_id: uuid.UUID,
    display_name: str | None = None,
    ttl: timedelta = DEFAULT_TOKEN_TTL,
) -> tuple[str, str]:
    """
    Generates a least-privilege short-lived JWT token scoped EXCLUSIVELY to the client App room.
    Under NO circumstances will this token provide access to the PSTN room or administrative functions.
    """
    room_name = get_app_room_name(session_id)

    # Architectural invariant: ensure room name strictly targets App room and NEVER PSTN room
    if not room_name.endswith("-app") or room_name.endswith("-pstn"):
        raise ValueError(f"Security violation: Attempted to generate client token for non-app room '{room_name}'")

    grants = api.VideoGrants(
        room_join=True,
        room=room_name,
        can_publish=True,
        can_subscribe=True,
        can_publish_data=True,
    )

    identity = str(device_id)
    name = display_name or f"User-{identity[:8]}"

    token = (
        api.AccessToken(api_key, api_secret)
        .with_identity(identity)
        .with_name(name)
        .with_grants(grants)
        .with_ttl(ttl)
        .to_jwt()
    )

    logger.info(
        "Issued least-privilege LiveKit token for device_id=%s in room=%s (ttl=%s)",
        device_id,
        room_name,
        ttl,
    )
    return room_name, token
