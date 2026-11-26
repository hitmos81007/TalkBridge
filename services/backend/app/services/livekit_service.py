"""
LiveKit Cloud real-time media, room token, and SIP telephony gateway service.
Enforces strict room isolation between App client and PSTN gateway per Document 02 & Document 05.
"""

from __future__ import annotations

import logging
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from livekit import api
from livekit.protocol import room as room_proto
from livekit.protocol import sip as sip_proto

from app.core.config import Settings

logger = logging.getLogger("talkbridge.livekit")

DEFAULT_TOKEN_TTL = timedelta(minutes=15)  # 900 seconds short-lived token


def get_app_room_name(session_id: uuid.UUID) -> str:
    """Returns canonical isolated room name for initiating mobile application client."""
    return f"tb-call-{session_id}-app"


def get_pstn_room_name(session_id: uuid.UUID) -> str:
    """Returns canonical isolated room name for PSTN SIP trunk / telephony gateway."""
    return f"tb-call-{session_id}-pstn"


def get_peer_room_name(session_id: uuid.UUID) -> str:
    """Returns canonical isolated room name for Mode A Internet Call recipient app client."""
    return f"tb-call-{session_id}-peer"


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

    return room_name, token


def generate_peer_room_token(
    api_key: str,
    api_secret: str,
    session_id: uuid.UUID,
    peer_device_id: uuid.UUID,
    display_name: str | None = None,
    ttl: timedelta = DEFAULT_TOKEN_TTL,
) -> tuple[str, str]:
    """
    Generates a least-privilege short-lived JWT token scoped EXCLUSIVELY to the Internet Peer room.
    Under NO circumstances will this token grant access to the -app or -pstn rooms.
    """
    room_name = get_peer_room_name(session_id)
    if not room_name.endswith("-peer") or room_name.endswith("-app") or room_name.endswith("-pstn"):
        raise ValueError(f"Security violation: Attempted to generate peer token for invalid room '{room_name}'")

    grants = api.VideoGrants(
        room_join=True,
        room=room_name,
        can_publish=True,
        can_subscribe=True,
        can_publish_data=True,
    )

    identity = str(peer_device_id)
    name = display_name or f"Peer-{identity[:8]}"

    token = (
        api.AccessToken(api_key, api_secret)
        .with_identity(identity)
        .with_name(name)
        .with_grants(grants)
        .with_ttl(ttl)
        .to_jwt()
    )
    return room_name, token


def generate_worker_room_token(
    api_key: str,
    api_secret: str,
    room_name: str,
    worker_identity: str,
    ttl: timedelta = DEFAULT_TOKEN_TTL,
) -> str:
    """
    Generates a least-privilege token for the TalkBridge media worker to connect to ONE isolated room.
    Workers receive separate tokens for app and peer/pstn rooms, never cross-connecting participants.
    """
    if not room_name.startswith("tb-call-") or not room_name.endswith(("-app", "-pstn", "-peer")):
        raise ValueError(f"Security violation: Worker room '{room_name}' violates canonical naming")

    grants = api.VideoGrants(
        room_join=True,
        room=room_name,
        can_publish=True,
        can_subscribe=True,
        can_publish_data=room_name.endswith(("-app", "-peer")),
    )

    return (
        api.AccessToken(api_key, api_secret)
        .with_identity(worker_identity)
        .with_name("TalkBridge-Worker")
        .with_grants(grants)
        .with_ttl(ttl)
        .to_jwt()
    )


@dataclass
class SipParticipantResult:
    """Sanitized result from creating an outbound SIP participant in LiveKit PSTN room."""

    participant_id: str
    participant_identity: str
    room_name: str
    sip_call_id: str


@dataclass
class LiveKitSipDiagnostics:
    """Sanitized status of LiveKit SIP trunks and dispatch rules."""

    configured: bool
    inbound_trunk_ids: list[str] = field(default_factory=list)
    outbound_trunk_ids: list[str] = field(default_factory=list)
    dispatch_rule_ids: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass(frozen=True)
class RoomParticipantInfo:
    """Server-verified participant snapshot in one isolated LiveKit room."""

    identity: str
    kind: str
    state: str


class LiveKitSipError(Exception):
    """Error raised during LiveKit SIP/Room operations."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class LiveKitSipGateway(ABC):
    """Testable abstraction for LiveKit Cloud SIP trunk inspection, outbound dialing, and room teardown."""

    @abstractmethod
    async def inspect_sip_setup(self) -> LiveKitSipDiagnostics:
        """Lists configured SIP trunks and dispatch rules."""

    @abstractmethod
    async def create_outbound_sip_participant(
        self,
        *,
        session_id: uuid.UUID,
        pstn_room_name: str,
        destination_e164: str,
        sip_trunk_id: str,
        participant_identity: str,
        participant_name: str = "PSTN Participant",
        ringing_timeout_seconds: int = 30,
        max_call_duration_seconds: int = 600,
    ) -> SipParticipantResult:
        """Creates an outbound SIP participant strictly inside tb-call-{session_id}-pstn."""

    @abstractmethod
    async def list_room_participants(self, room_name: str) -> list[RoomParticipantInfo]:
        """Returns active server-observed participants in a single isolated room."""

    @abstractmethod
    async def disconnect_call_rooms(
        self,
        *,
        app_room_name: str,
        pstn_room_name: str | None = None,
        peer_room_name: str | None = None,
        sip_participant_identity: str | None = None,
    ) -> None:
        """Removes SIP participant if present and closes both isolated rooms cleanly."""


class LiveKitCloudSipGateway(LiveKitSipGateway):
    """Production LiveKit Cloud SIP & Room API gateway."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _create_client(self) -> api.LiveKitAPI:
        if not (self.settings.LIVEKIT_URL and self.settings.LIVEKIT_API_KEY and self.settings.LIVEKIT_API_SECRET):
            raise LiveKitSipError("LIVEKIT_UNCONFIGURED", "LiveKit Cloud credentials are not configured")
        return api.LiveKitAPI(
            url=self.settings.LIVEKIT_URL,
            api_key=self.settings.LIVEKIT_API_KEY,
            api_secret=self.settings.LIVEKIT_API_SECRET,
        )

    async def inspect_sip_setup(self) -> LiveKitSipDiagnostics:
        if not (self.settings.LIVEKIT_URL and self.settings.LIVEKIT_API_KEY and self.settings.LIVEKIT_API_SECRET):
            return LiveKitSipDiagnostics(configured=False, error="LiveKit credentials missing")

        lk = self._create_client()
        try:
            in_trunks = await lk.sip.list_inbound_trunk(sip_proto.ListSIPInboundTrunkRequest())
            out_trunks = await lk.sip.list_outbound_trunk(sip_proto.ListSIPOutboundTrunkRequest())
            rules = await lk.sip.list_dispatch_rule(sip_proto.ListSIPDispatchRuleRequest())
            return LiveKitSipDiagnostics(
                configured=True,
                inbound_trunk_ids=[t.sip_trunk_id for t in in_trunks.items],
                outbound_trunk_ids=[t.sip_trunk_id for t in out_trunks.items],
                dispatch_rule_ids=[r.sip_dispatch_rule_id for r in rules.items],
            )
        except Exception as exc:
            logger.warning("Failed to inspect LiveKit SIP setup: %s", type(exc).__name__)
            return LiveKitSipDiagnostics(configured=True, error=f"{type(exc).__name__}: {exc}")
        finally:
            await lk.aclose()

    async def create_outbound_sip_participant(
        self,
        *,
        session_id: uuid.UUID,
        pstn_room_name: str,
        destination_e164: str,
        sip_trunk_id: str,
        participant_identity: str,
        participant_name: str = "PSTN Participant",
        ringing_timeout_seconds: int = 30,
        max_call_duration_seconds: int = 600,
    ) -> SipParticipantResult:
        expected_pstn_room = get_pstn_room_name(session_id)
        if pstn_room_name != expected_pstn_room or not pstn_room_name.endswith("-pstn"):
            raise ValueError(
                f"Security violation: SIP participant must join '{expected_pstn_room}', got '{pstn_room_name}'"
            )
        if not sip_trunk_id:
            raise LiveKitSipError("MISSING_OUTBOUND_TRUNK", "LIVEKIT_SIP_OUTBOUND_TRUNK_ID is not configured")

        lk = self._create_client()
        try:
            req = sip_proto.CreateSIPParticipantRequest(
                sip_trunk_id=sip_trunk_id,
                sip_call_to=destination_e164,
                room_name=pstn_room_name,
                participant_identity=participant_identity,
                participant_name=participant_name,
                play_ringtone=True,
                wait_until_answered=False,
            )
            info = await lk.sip.create_sip_participant(req)
            return SipParticipantResult(
                participant_id=info.participant_id,
                participant_identity=info.participant_identity,
                room_name=info.room_name or pstn_room_name,
                sip_call_id=info.sip_call_id,
            )
        except Exception as exc:
            logger.warning("CreateSIPParticipant failed for session %s: %s", session_id, type(exc).__name__)
            raise LiveKitSipError("SIP_ORIGINATION_FAILED", f"Failed to originate SIP leg: {exc}") from exc
        finally:
            await lk.aclose()

    async def list_room_participants(self, room_name: str) -> list[RoomParticipantInfo]:
        if not (self.settings.LIVEKIT_URL and self.settings.LIVEKIT_API_KEY and self.settings.LIVEKIT_API_SECRET):
            return []

        lk = self._create_client()
        try:
            res = await lk.room.list_participants(room_proto.ListParticipantsRequest(room=room_name))
            return [
                RoomParticipantInfo(
                    identity=p.identity,
                    kind=str(p.kind),
                    state=str(p.state),
                )
                for p in (res.participants or [])
            ]
        except Exception:
            return []
        finally:
            await lk.aclose()

    async def disconnect_call_rooms(
        self,
        *,
        app_room_name: str,
        pstn_room_name: str | None = None,
        peer_room_name: str | None = None,
        sip_participant_identity: str | None = None,
    ) -> None:
        if not (self.settings.LIVEKIT_URL and self.settings.LIVEKIT_API_KEY and self.settings.LIVEKIT_API_SECRET):
            return

        lk = self._create_client()
        try:
            if sip_participant_identity and pstn_room_name:
                try:
                    await lk.room.remove_participant(
                        room_proto.RoomParticipantIdentity(
                            room=pstn_room_name,
                            identity=sip_participant_identity,
                        )
                    )
                except Exception:
                    logger.debug("SIP participant %s already removed from %s", sip_participant_identity, pstn_room_name)

            rooms_to_delete = [r for r in (pstn_room_name, peer_room_name, app_room_name) if r]
            for r_name in rooms_to_delete:
                try:
                    await lk.room.delete_room(room_proto.DeleteRoomRequest(room=r_name))
                except Exception:
                    logger.debug("Room %s already closed or missing", r_name)
        finally:
            await lk.aclose()


class FakeLiveKitSipGateway(LiveKitSipGateway):
    """Deterministic fake LiveKit SIP gateway for unit testing without LiveKit Cloud billing/calls."""

    def __init__(
        self,
        *,
        inbound_trunk_ids: list[str] | None = None,
        outbound_trunk_ids: list[str] | None = None,
        fail_origination: LiveKitSipError | None = None,
    ) -> None:
        self.inbound_trunk_ids = inbound_trunk_ids if inbound_trunk_ids is not None else ["ST_IN_FAKE"]
        self.outbound_trunk_ids = outbound_trunk_ids if outbound_trunk_ids is not None else ["ST_OUT_FAKE"]
        self.fail_origination = fail_origination
        self.originated_calls: list[dict[str, Any]] = []
        self.disconnected_rooms: list[tuple[str, str, str | None]] = []
        self.room_participants: dict[str, list[RoomParticipantInfo]] = {}

    def add_room_participant(
        self,
        room_name: str,
        identity: str,
        *,
        kind: str = "STANDARD",
        state: str = "ACTIVE",
    ) -> None:
        existing = [p for p in self.room_participants.get(room_name, []) if p.identity != identity]
        existing.append(RoomParticipantInfo(identity=identity, kind=kind, state=state))
        self.room_participants[room_name] = existing

    def remove_room_participant(self, room_name: str, identity: str) -> None:
        if room_name in self.room_participants:
            self.room_participants[room_name] = [p for p in self.room_participants[room_name] if p.identity != identity]

    async def list_room_participants(self, room_name: str) -> list[RoomParticipantInfo]:
        return list(self.room_participants.get(room_name, []))

    async def inspect_sip_setup(self) -> LiveKitSipDiagnostics:
        return LiveKitSipDiagnostics(
            configured=True,
            inbound_trunk_ids=list(self.inbound_trunk_ids),
            outbound_trunk_ids=list(self.outbound_trunk_ids),
            dispatch_rule_ids=["SDR_FAKE"] if self.inbound_trunk_ids else [],
        )

    async def create_outbound_sip_participant(
        self,
        *,
        session_id: uuid.UUID,
        pstn_room_name: str,
        destination_e164: str,
        sip_trunk_id: str,
        participant_identity: str,
        participant_name: str = "PSTN Participant",
        ringing_timeout_seconds: int = 30,
        max_call_duration_seconds: int = 600,
    ) -> SipParticipantResult:
        expected_pstn_room = get_pstn_room_name(session_id)
        if pstn_room_name != expected_pstn_room or not pstn_room_name.endswith("-pstn"):
            raise ValueError(
                f"Security violation: SIP participant must join '{expected_pstn_room}', got '{pstn_room_name}'"
            )
        if not sip_trunk_id:
            raise LiveKitSipError("MISSING_OUTBOUND_TRUNK", "LIVEKIT_SIP_OUTBOUND_TRUNK_ID is not configured")
        if self.fail_origination is not None:
            raise self.fail_origination

        sip_call_id = f"SCL_FAKE_{len(self.originated_calls) + 1}"
        self.originated_calls.append(
            {
                "session_id": str(session_id),
                "pstn_room_name": pstn_room_name,
                "destination_e164": destination_e164,
                "sip_trunk_id": sip_trunk_id,
                "participant_identity": participant_identity,
                "sip_call_id": sip_call_id,
            }
        )
        return SipParticipantResult(
            participant_id=f"PA_FAKE_{len(self.originated_calls)}",
            participant_identity=participant_identity,
            room_name=pstn_room_name,
            sip_call_id=sip_call_id,
        )

    async def disconnect_call_rooms(
        self,
        *,
        app_room_name: str,
        pstn_room_name: str | None = None,
        peer_room_name: str | None = None,
        sip_participant_identity: str | None = None,
    ) -> None:
        self.disconnected_rooms.append(
            (app_room_name, pstn_room_name or peer_room_name or "", sip_participant_identity)
        )
