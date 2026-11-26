"""
Unified PSTN Provider Readiness Diagnostic Service.
Inspects Exotel credentials/DID/SIP entitlement, LiveKit inbound/outbound SIP trunks,
dispatch rules, callback URL, allowlists, and consent/worker readiness without leaking
secrets or creating billable provider resources.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.core.config import Settings
from app.services.exotel_service import (
    ExotelErrorCategory,
    ExotelGateway,
    ExotelSipConfig,
    HttpExotelGateway,
)
from app.services.livekit_service import LiveKitSipGateway


@dataclass
class PstnReadinessReport:
    """Sanitized inbound and outbound PSTN readiness diagnostic report."""

    overall_status: str  # "ready" | "provider_blocked" | "configuration_blocked"
    inbound_ready: bool
    outbound_ready: bool
    exotel_credentials_configured: bool
    exotel_did_configured: bool
    exotel_sip_entitled: bool
    exotel_sip_endpoint_configured: bool
    exotel_transport: str
    livekit_media_configured: bool
    livekit_inbound_trunk_configured: bool
    livekit_outbound_trunk_configured: bool
    livekit_dispatch_rules_count: int
    callback_url_configured: bool
    callback_url_https: bool
    destination_allowlist_configured: bool
    consent_mechanism_ready: bool
    missing_requirements: list[str] = field(default_factory=list)
    provider_blockers: list[str] = field(default_factory=list)
    exotel_action_checklist: list[str] = field(default_factory=list)
    sanitized_details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall_status": self.overall_status,
            "inbound_ready": self.inbound_ready,
            "outbound_ready": self.outbound_ready,
            "exotel_credentials_configured": self.exotel_credentials_configured,
            "exotel_did_configured": self.exotel_did_configured,
            "exotel_sip_entitled": self.exotel_sip_entitled,
            "exotel_sip_endpoint_configured": self.exotel_sip_endpoint_configured,
            "exotel_transport": self.exotel_transport,
            "livekit_media_configured": self.livekit_media_configured,
            "livekit_inbound_trunk_configured": self.livekit_inbound_trunk_configured,
            "livekit_outbound_trunk_configured": self.livekit_outbound_trunk_configured,
            "livekit_dispatch_rules_count": self.livekit_dispatch_rules_count,
            "callback_url_configured": self.callback_url_configured,
            "callback_url_https": self.callback_url_https,
            "destination_allowlist_configured": self.destination_allowlist_configured,
            "consent_mechanism_ready": self.consent_mechanism_ready,
            "missing_requirements": self.missing_requirements,
            "provider_blockers": self.provider_blockers,
            "exotel_action_checklist": self.exotel_action_checklist,
            "sanitized_details": self.sanitized_details,
        }


async def evaluate_pstn_readiness(
    *,
    settings: Settings,
    sip_gateway: LiveKitSipGateway,
    exotel_gateway: ExotelGateway | None = None,
    probe_external: bool = False,
) -> PstnReadinessReport:
    """
    Safely evaluates inbound and outbound Mode B (Regular Number / PSTN) readiness.
    Never creates or modifies billable resources and never exposes raw credentials.
    """
    missing: list[str] = []
    blockers: list[str] = []

    exotel_cfg, exotel_errors = ExotelSipConfig.from_settings(settings)
    exotel_creds_ok = bool(settings.EXOTEL_ACCOUNT_SID and settings.EXOTEL_API_KEY and settings.EXOTEL_API_TOKEN)
    exotel_did_ok = bool(settings.EXOTEL_DID_E164 and exotel_cfg is not None)
    exotel_sip_endpoint_ok = bool(exotel_cfg and exotel_cfg.is_outbound_sip_ready)

    if not exotel_creds_ok:
        missing.append("Exotel API credentials (EXOTEL_ACCOUNT_SID, EXOTEL_API_KEY, EXOTEL_API_TOKEN)")
    if not exotel_did_ok:
        missing.append("Assigned Exophone DID in E.164 format (EXOTEL_DID_E164)")
    if exotel_errors and not exotel_creds_ok:
        pass  # Already summarized above
    elif exotel_errors:
        missing.extend(exotel_errors)

    exotel_entitled = False
    exotel_diag: dict[str, Any] = {}
    if probe_external and exotel_cfg is not None:
        gw = exotel_gateway or HttpExotelGateway(exotel_cfg, exotel_errors)
        ent = gw.check_entitlement_and_trunks()
        exotel_entitled = ent.sip_trunking_entitled
        exotel_diag = ent.to_dict()
        if not ent.sip_trunking_entitled:
            if ent.error_category == ExotelErrorCategory.ENTITLEMENT_UNAVAILABLE:
                blockers.append(ent.diagnostic_message or "Exotel Dynamic SIP Trunking v2 not enabled on account")
            elif ent.error_category:
                blockers.append(f"Exotel probe failed ({ent.error_category.value}): {ent.diagnostic_message}")
    elif exotel_gateway is not None:
        ent = exotel_gateway.check_entitlement_and_trunks()
        exotel_entitled = ent.sip_trunking_entitled
        exotel_diag = ent.to_dict()
        if not ent.sip_trunking_entitled and ent.diagnostic_message:
            blockers.append(ent.diagnostic_message)
    else:
        # Offline config-only evaluation
        exotel_entitled = bool(settings.EXOTEL_TRUNK_SID and exotel_sip_endpoint_ok)
        if not exotel_entitled:
            blockers.append(
                "Exotel Dynamic SIP v2 trunk not provisioned (EXOTEL_TRUNK_SID / SIP digest credentials missing)"
            )

    livekit_media_ok = bool(settings.LIVEKIT_URL and settings.LIVEKIT_API_KEY and settings.LIVEKIT_API_SECRET)
    lk_inbound_cfg = bool(settings.LIVEKIT_SIP_INBOUND_TRUNK_ID)
    lk_outbound_cfg = bool(settings.LIVEKIT_SIP_OUTBOUND_TRUNK_ID)

    if not livekit_media_ok:
        missing.append("LiveKit Cloud credentials (LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET)")
    if not lk_inbound_cfg:
        missing.append("LiveKit inbound SIP trunk ID (LIVEKIT_SIP_INBOUND_TRUNK_ID)")
    if not lk_outbound_cfg:
        missing.append("LiveKit outbound SIP trunk ID (LIVEKIT_SIP_OUTBOUND_TRUNK_ID)")

    dispatch_count = 0
    lk_diag_summary: dict[str, Any] = {"configured": livekit_media_ok}
    if probe_external or not isinstance(sip_gateway, type(None)):
        # Inspect LiveKit SIP trunks/dispatch rules safely (read-only) when configured or using fake gateway
        try:
            lk_diag = await sip_gateway.inspect_sip_setup()
            dispatch_count = len(lk_diag.dispatch_rule_ids)
            lk_diag_summary = {
                "configured": lk_diag.configured,
                "inbound_trunk_count": len(lk_diag.inbound_trunk_ids),
                "outbound_trunk_count": len(lk_diag.outbound_trunk_ids),
                "dispatch_rule_count": dispatch_count,
                "error": lk_diag.error,
            }
            if lk_diag.configured and dispatch_count == 0:
                missing.append("LiveKit SIP dispatch rule routing inbound DID calls to isolated -pstn rooms")
        except Exception as exc:
            lk_diag_summary["error"] = type(exc).__name__

    callback_url = (settings.APP_BASE_URL or "").strip()
    callback_configured = bool(callback_url)
    callback_https = callback_url.lower().startswith("https://")
    if not callback_configured:
        missing.append("Public HTTPS webhook callback URL (APP_BASE_URL)")
    elif not callback_https and settings.is_production:
        missing.append("APP_BASE_URL must use https:// in production for LiveKit/Exotel webhooks")

    allowlist = settings.allowed_destinations_list()
    allowlist_ok = len(allowlist) > 0 or not settings.is_production
    if not allowlist_ok:
        missing.append("DEMO_ALLOWED_DESTINATIONS E.164 allowlist required in production")

    consent_ready = bool(settings.ENABLE_LOCAL_WORKER_SPAWN and livekit_media_ok)

    outbound_ready = (
        exotel_creds_ok
        and exotel_did_ok
        and exotel_entitled
        and exotel_sip_endpoint_ok
        and livekit_media_ok
        and lk_outbound_cfg
        and consent_ready
    )
    inbound_ready = (
        exotel_creds_ok
        and exotel_did_ok
        and exotel_entitled
        and livekit_media_ok
        and lk_inbound_cfg
        and dispatch_count > 0
        and callback_configured
        and consent_ready
    )

    if outbound_ready and inbound_ready:
        overall_status = "ready"
    elif blockers and not missing:
        overall_status = "provider_blocked"
    elif blockers:
        overall_status = "provider_blocked"
    else:
        overall_status = "configuration_blocked"

    checklist = [
        "1. Request Exotel Dynamic SIP Trunking v2 activation on your paid Exotel account (Trial rejects /v2/.../trunks with HTTP 400).",
        "2. Confirm an assigned Exophone DID in E.164 format (EXOTEL_DID_E164) and attach it to the SIP trunk.",
        "3. Obtain Exotel SIP edge host, port (5060/5061), transport (tcp/tls), and SIP digest username/password.",
        "4. Configure Exotel inbound SIP URI -> LiveKit Cloud SIP endpoint and create LiveKit Inbound Trunk + Dispatch Rule (tb-call-{session}-pstn).",
        "5. Create LiveKit Outbound Trunk pointing to Exotel SIP edge and set LIVEKIT_SIP_OUTBOUND_TRUNK_ID + LIVEKIT_SIP_INBOUND_TRUNK_ID.",
        "6. Set public HTTPS APP_BASE_URL so LiveKit/Exotel signed webhooks reach /v1/webhooks/livekit and /v1/webhooks/exotel.",
    ]

    return PstnReadinessReport(
        overall_status=overall_status,
        inbound_ready=inbound_ready,
        outbound_ready=outbound_ready,
        exotel_credentials_configured=exotel_creds_ok,
        exotel_did_configured=exotel_did_ok,
        exotel_sip_entitled=exotel_entitled,
        exotel_sip_endpoint_configured=exotel_sip_endpoint_ok,
        exotel_transport=settings.EXOTEL_SIP_TRANSPORT,
        livekit_media_configured=livekit_media_ok,
        livekit_inbound_trunk_configured=lk_inbound_cfg,
        livekit_outbound_trunk_configured=lk_outbound_cfg,
        livekit_dispatch_rules_count=dispatch_count,
        callback_url_configured=callback_configured,
        callback_url_https=callback_https,
        destination_allowlist_configured=allowlist_ok,
        consent_mechanism_ready=consent_ready,
        missing_requirements=missing,
        provider_blockers=blockers,
        exotel_action_checklist=checklist,
        sanitized_details={
            "exotel": exotel_diag or (exotel_cfg.sanitized_summary() if exotel_cfg else {"configured": False}),
            "livekit_sip": lk_diag_summary,
            "allowed_destination_count": len(allowlist),
        },
    )
