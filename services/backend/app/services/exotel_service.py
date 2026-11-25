"""
Exotel Telephony & Dynamic SIP Trunking Gateway Service.
Supports strict configuration validation, HTTP Basic auth API requests with timeouts,
provider error classification, missing-entitlement detection, and sanitized diagnostics.
"""

from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field, field_validator

from app.core.config import Settings

logger = logging.getLogger("talkbridge.exotel")

E164_REGEX = re.compile(r"^\+[1-9]\d{6,14}$")
ALLOWED_EXOTEL_API_HOSTS = {"api.exotel.com", "api.in.exotel.com"}
SipTransport = Literal["tcp", "tls", "udp"]


class ExotelErrorCategory(StrEnum):
    """Classified failure modes for Exotel provider requests."""

    MISSING_CONFIG = "missing_config"
    UNAUTHORIZED = "unauthorized"
    ENTITLEMENT_UNAVAILABLE = "entitlement_unavailable"
    RATE_LIMITED = "rate_limited"
    TIMEOUT = "timeout"
    NETWORK_ERROR = "network_error"
    INVALID_DESTINATION = "invalid_destination"
    PROVIDER_SERVER_ERROR = "provider_server_error"
    UNKNOWN = "unknown"


class ExotelGatewayError(Exception):
    """Typed exception carrying sanitized classification without exposing secrets."""

    def __init__(
        self,
        category: ExotelErrorCategory,
        message: str,
        http_status: int | None = None,
    ) -> None:
        super().__init__(message)
        self.category = category
        self.message = message
        self.http_status = http_status


class ExotelSipConfig(BaseModel):
    """Validated Exotel API and Dynamic SIP Trunking configuration."""

    account_sid: str = Field(min_length=2)
    api_key: str = Field(min_length=2)
    api_token: str = Field(min_length=2)
    api_host: str = Field(default="api.exotel.com")
    did_e164: str = Field(description="Assigned Exophone DID in E.164 format")
    trunk_sid: str | None = Field(default=None)
    sip_host: str | None = Field(default=None, description="Provider SIP edge host/FQDN")
    sip_port: int = Field(default=5060, ge=1, le=65535)
    sip_transport: SipTransport = Field(default="tcp")
    sip_username: str | None = Field(default=None)
    sip_password: str | None = Field(default=None)
    connect_timeout_seconds: float = Field(default=5.0, gt=0.0, le=30.0)
    read_timeout_seconds: float = Field(default=10.0, gt=0.0, le=60.0)

    @field_validator("api_host")
    @classmethod
    def validate_api_host(cls, v: str) -> str:
        host = v.strip().lower()
        if host not in ALLOWED_EXOTEL_API_HOSTS:
            raise ValueError(f"Unsupported Exotel API host '{v}'. Must be one of {sorted(ALLOWED_EXOTEL_API_HOSTS)}")
        return host

    @field_validator("did_e164")
    @classmethod
    def validate_did_e164(cls, v: str) -> str:
        if not E164_REGEX.match(v.strip()):
            raise ValueError(f"EXOTEL_DID_E164 '{v}' must be valid E.164 format (e.g. +918047291593)")
        return v.strip()

    @property
    def has_sip_digest_credentials(self) -> bool:
        return bool(self.sip_host and self.sip_username and self.sip_password)

    @property
    def is_outbound_sip_ready(self) -> bool:
        return bool(self.trunk_sid and self.has_sip_digest_credentials)

    def sanitized_summary(self) -> dict[str, Any]:
        """Returns diagnostics safe for logging and health endpoints without secrets."""
        return {
            "account_sid_configured": bool(self.account_sid),
            "api_host": self.api_host,
            "did_e164": self.did_e164,
            "trunk_sid": self.trunk_sid,
            "sip_host": self.sip_host,
            "sip_port": self.sip_port,
            "sip_transport": self.sip_transport,
            "sip_username_configured": bool(self.sip_username),
            "sip_password_configured": bool(self.sip_password),
            "outbound_sip_ready": self.is_outbound_sip_ready,
        }

    @classmethod
    def from_settings(cls, settings: Settings) -> tuple[ExotelSipConfig | None, list[str]]:
        """
        Builds and validates ExotelSipConfig from application Settings.
        Returns (config, missing_or_invalid_reasons). Never raises on missing fields.
        """
        missing: list[str] = []
        if not settings.EXOTEL_ACCOUNT_SID:
            missing.append("EXOTEL_ACCOUNT_SID")
        if not settings.EXOTEL_API_KEY:
            missing.append("EXOTEL_API_KEY")
        if not settings.EXOTEL_API_TOKEN:
            missing.append("EXOTEL_API_TOKEN")
        if not settings.EXOTEL_DID_E164:
            missing.append("EXOTEL_DID_E164")

        if missing:
            return None, [f"Missing required setting: {item}" for item in missing]

        try:
            transport_val = settings.EXOTEL_SIP_TRANSPORT.lower().strip()
            if transport_val not in ("tcp", "tls", "udp"):
                return None, [f"Invalid EXOTEL_SIP_TRANSPORT '{settings.EXOTEL_SIP_TRANSPORT}'"]

            cfg = cls(
                account_sid=settings.EXOTEL_ACCOUNT_SID or "",
                api_key=settings.EXOTEL_API_KEY or "",
                api_token=settings.EXOTEL_API_TOKEN or "",
                api_host=settings.EXOTEL_API_HOST,
                did_e164=settings.EXOTEL_DID_E164 or "",
                trunk_sid=settings.EXOTEL_TRUNK_SID,
                sip_host=settings.EXOTEL_SIP_HOST,
                sip_port=settings.EXOTEL_SIP_PORT,
                sip_transport=transport_val,  # type: ignore[arg-type]
                sip_username=settings.EXOTEL_SIP_USERNAME,
                sip_password=settings.EXOTEL_SIP_PASSWORD,
            )
            return cfg, []
        except Exception as exc:
            return None, [f"Configuration validation error: {exc}"]


@dataclass
class ExotelEntitlementStatus:
    """Result of probing Exotel account & Dynamic SIP Trunking readiness."""

    account_active: bool
    account_type: str | None = None
    sip_trunking_entitled: bool = False
    trunk_sids: list[str] = field(default_factory=list)
    available_exophones: list[str] = field(default_factory=list)
    error_category: ExotelErrorCategory | None = None
    diagnostic_message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "account_active": self.account_active,
            "account_type": self.account_type,
            "sip_trunking_entitled": self.sip_trunking_entitled,
            "trunk_count": len(self.trunk_sids),
            "exophone_count": len(self.available_exophones),
            "error_category": self.error_category.value if self.error_category else None,
            "diagnostic_message": self.diagnostic_message,
        }


class ExotelGateway(ABC):
    """Testable provider interface for Exotel account and Dynamic SIP Trunking checks."""

    @abstractmethod
    def check_entitlement_and_trunks(self) -> ExotelEntitlementStatus:
        """Verifies account type, Exophones, and Dynamic SIP v2 entitlement without creating billable calls."""

    @abstractmethod
    def list_trunks(self) -> list[dict[str, Any]]:
        """Lists Dynamic SIP trunks via Exotel v2 Trunks API."""

    @abstractmethod
    def create_trunk(self, trunk_name: str, domain_name: str) -> dict[str, Any]:
        """Provisions a Dynamic SIP trunk if entitled."""

    @abstractmethod
    def safe_diagnostics(self) -> dict[str, Any]:
        """Returns sanitized gateway status with zero credentials."""


def classify_exotel_http_error(status_code: int, body_text: str) -> ExotelGatewayError:
    """Classifies Exotel HTTP/REST responses cleanly without leaking credentials."""
    lowered = body_text.lower()
    if status_code in (401, 403):
        return ExotelGatewayError(
            category=ExotelErrorCategory.UNAUTHORIZED,
            message="Exotel authentication rejected or account lacks API cluster authorization.",
            http_status=status_code,
        )
    if status_code == 400 and ("version v2 not supported" in lowered or "not enabled" in lowered or "sip" in lowered):
        return ExotelGatewayError(
            category=ExotelErrorCategory.ENTITLEMENT_UNAVAILABLE,
            message="Exotel Dynamic SIP Trunking v2 API is not enabled on this account (trial/unprovisioned).",
            http_status=status_code,
        )
    if status_code == 429:
        return ExotelGatewayError(
            category=ExotelErrorCategory.RATE_LIMITED,
            message="Exotel API rate limit reached.",
            http_status=status_code,
        )
    if 500 <= status_code < 600:
        return ExotelGatewayError(
            category=ExotelErrorCategory.PROVIDER_SERVER_ERROR,
            message=f"Exotel upstream server error ({status_code}).",
            http_status=status_code,
        )
    return ExotelGatewayError(
        category=ExotelErrorCategory.UNKNOWN,
        message=f"Exotel returned unexpected HTTP status {status_code}.",
        http_status=status_code,
    )


class HttpExotelGateway(ExotelGateway):
    """Production HTTP gateway communicating with Exotel REST APIs using HTTPS and bounded timeouts."""

    def __init__(
        self,
        config: ExotelSipConfig | None,
        config_errors: list[str] | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.config = config
        self.config_errors = config_errors or []
        self._transport = transport

    def _build_client(self) -> httpx.Client:
        assert self.config is not None
        timeout = httpx.Timeout(
            connect=self.config.connect_timeout_seconds,
            read=self.config.read_timeout_seconds,
            write=self.config.read_timeout_seconds,
            pool=self.config.connect_timeout_seconds,
        )
        return httpx.Client(
            base_url=f"https://{self.config.api_host}",
            auth=(self.config.api_key, self.config.api_token),
            timeout=timeout,
            transport=self._transport,
        )

    def _require_config(self) -> ExotelSipConfig:
        if self.config is None:
            reason = "; ".join(self.config_errors) if self.config_errors else "Exotel config incomplete"
            raise ExotelGatewayError(ExotelErrorCategory.MISSING_CONFIG, reason)
        return self.config

    def check_entitlement_and_trunks(self) -> ExotelEntitlementStatus:
        if self.config is None:
            return ExotelEntitlementStatus(
                account_active=False,
                error_category=ExotelErrorCategory.MISSING_CONFIG,
                diagnostic_message="; ".join(self.config_errors) or "Exotel configuration missing",
            )

        account_active = False
        account_type: str | None = None
        exophones: list[str] = []

        try:
            with self._build_client() as client:
                # 1. Inspect account status & type
                acct_res = client.get(f"/v1/Accounts/{self.config.account_sid}.json")
                if acct_res.status_code != 200:
                    err = classify_exotel_http_error(acct_res.status_code, acct_res.text)
                    return ExotelEntitlementStatus(
                        account_active=False,
                        error_category=err.category,
                        diagnostic_message=err.message,
                    )
                acct_data = acct_res.json().get("Account", {})
                account_active = str(acct_data.get("Status", "")).lower() == "active"
                account_type = acct_data.get("Type")

                # 2. Inspect provisioned Exophones
                num_res = client.get(f"/v2_beta/Accounts/{self.config.account_sid}/IncomingPhoneNumbers")
                if num_res.status_code == 200:
                    items = num_res.json().get("incoming_phone_numbers", [])
                    exophones = [item["phone_number"] for item in items if item.get("phone_number")]

                # 3. Probe Dynamic SIP Trunking v2 availability (read-only)
                trunk_res = client.get(f"/v2/accounts/{self.config.account_sid}/trunks")
                if trunk_res.status_code != 200:
                    err = classify_exotel_http_error(trunk_res.status_code, trunk_res.text)
                    return ExotelEntitlementStatus(
                        account_active=account_active,
                        account_type=account_type,
                        sip_trunking_entitled=False,
                        available_exophones=exophones,
                        error_category=err.category,
                        diagnostic_message=err.message,
                    )

                trunk_payload = trunk_res.json()
                raw_trunks = trunk_payload.get("response", []) if isinstance(trunk_payload, dict) else []
                trunk_sids = [
                    str(item.get("data", item).get("trunk_sid"))
                    for item in raw_trunks
                    if isinstance(item, dict) and (item.get("data", item).get("trunk_sid"))
                ]
                return ExotelEntitlementStatus(
                    account_active=account_active,
                    account_type=account_type,
                    sip_trunking_entitled=True,
                    trunk_sids=trunk_sids,
                    available_exophones=exophones,
                    diagnostic_message="Exotel Dynamic SIP Trunking v2 available.",
                )
        except httpx.TimeoutException as exc:
            logger.warning("Exotel entitlement check timed out: %s", type(exc).__name__)
            return ExotelEntitlementStatus(
                account_active=account_active,
                account_type=account_type,
                available_exophones=exophones,
                error_category=ExotelErrorCategory.TIMEOUT,
                diagnostic_message="Timed out connecting to Exotel API.",
            )
        except httpx.HTTPError as exc:
            logger.warning("Exotel network error during check: %s", type(exc).__name__)
            return ExotelEntitlementStatus(
                account_active=account_active,
                account_type=account_type,
                available_exophones=exophones,
                error_category=ExotelErrorCategory.NETWORK_ERROR,
                diagnostic_message="Network failure communicating with Exotel API.",
            )

    def list_trunks(self) -> list[dict[str, Any]]:
        cfg = self._require_config()
        try:
            with self._build_client() as client:
                res = client.get(f"/v2/accounts/{cfg.account_sid}/trunks")
                if res.status_code != 200:
                    raise classify_exotel_http_error(res.status_code, res.text)
                data = res.json()
                return data.get("response", []) if isinstance(data, dict) else []
        except httpx.TimeoutException as exc:
            raise ExotelGatewayError(ExotelErrorCategory.TIMEOUT, "Exotel list_trunks timed out") from exc
        except httpx.HTTPError as exc:
            raise ExotelGatewayError(ExotelErrorCategory.NETWORK_ERROR, "Exotel network error") from exc

    def create_trunk(self, trunk_name: str, domain_name: str) -> dict[str, Any]:
        cfg = self._require_config()
        try:
            with self._build_client() as client:
                res = client.post(
                    f"/v2/accounts/{cfg.account_sid}/trunks",
                    json={
                        "trunk_name": trunk_name,
                        "nso_code": "ANY-ANY",
                        "domain_name": domain_name,
                    },
                )
                if res.status_code not in (200, 201):
                    raise classify_exotel_http_error(res.status_code, res.text)
                return res.json()
        except httpx.TimeoutException as exc:
            raise ExotelGatewayError(ExotelErrorCategory.TIMEOUT, "Exotel create_trunk timed out") from exc
        except httpx.HTTPError as exc:
            raise ExotelGatewayError(ExotelErrorCategory.NETWORK_ERROR, "Exotel network error") from exc

    def safe_diagnostics(self) -> dict[str, Any]:
        if self.config is None:
            return {
                "configured": False,
                "errors": self.config_errors,
            }
        return {
            "configured": True,
            "sip_config": self.config.sanitized_summary(),
        }


class FakeExotelGateway(ExotelGateway):
    """Deterministic in-memory fake for testing without network or billable API calls."""

    def __init__(
        self,
        *,
        entitled: bool = True,
        account_type: str = "Full",
        did_e164: str = "+918047291593",
        trunk_sids: list[str] | None = None,
        fail_with: ExotelGatewayError | None = None,
    ) -> None:
        self.entitled = entitled
        self.account_type = account_type
        self.did_e164 = did_e164
        self.trunk_sids = trunk_sids if trunk_sids is not None else (["TRK_TEST_123"] if entitled else [])
        self.fail_with = fail_with
        self.created_trunks: list[dict[str, str]] = []

    def check_entitlement_and_trunks(self) -> ExotelEntitlementStatus:
        if self.fail_with:
            return ExotelEntitlementStatus(
                account_active=False,
                account_type=self.account_type,
                sip_trunking_entitled=False,
                error_category=self.fail_with.category,
                diagnostic_message=self.fail_with.message,
            )
        if not self.entitled:
            return ExotelEntitlementStatus(
                account_active=True,
                account_type="Trial",
                sip_trunking_entitled=False,
                available_exophones=[self.did_e164],
                error_category=ExotelErrorCategory.ENTITLEMENT_UNAVAILABLE,
                diagnostic_message="Exotel Dynamic SIP Trunking v2 not enabled on Trial account.",
            )
        return ExotelEntitlementStatus(
            account_active=True,
            account_type=self.account_type,
            sip_trunking_entitled=True,
            trunk_sids=list(self.trunk_sids),
            available_exophones=[self.did_e164],
            diagnostic_message="Exotel Dynamic SIP Trunking v2 ready.",
        )

    def list_trunks(self) -> list[dict[str, Any]]:
        if self.fail_with:
            raise self.fail_with
        if not self.entitled:
            raise ExotelGatewayError(
                ExotelErrorCategory.ENTITLEMENT_UNAVAILABLE,
                "Dynamic SIP Trunking not enabled.",
                http_status=400,
            )
        return [{"trunk_sid": sid} for sid in self.trunk_sids]

    def create_trunk(self, trunk_name: str, domain_name: str) -> dict[str, Any]:
        if self.fail_with:
            raise self.fail_with
        if not self.entitled:
            raise ExotelGatewayError(
                ExotelErrorCategory.ENTITLEMENT_UNAVAILABLE,
                "Dynamic SIP Trunking not enabled.",
                http_status=400,
            )
        trunk_sid = f"TRK_FAKE_{len(self.created_trunks) + 1}"
        self.trunk_sids.append(trunk_sid)
        record = {"trunk_sid": trunk_sid, "trunk_name": trunk_name, "domain_name": domain_name}
        self.created_trunks.append(record)
        return {"data": record}

    def safe_diagnostics(self) -> dict[str, Any]:
        return {
            "configured": True,
            "mode": "fake",
            "entitled": self.entitled,
            "did_e164": self.did_e164,
            "trunk_count": len(self.trunk_sids),
        }


def build_exotel_gateway(settings: Settings) -> ExotelGateway:
    """Factory creating an HttpExotelGateway backed by validated Settings."""
    config, errors = ExotelSipConfig.from_settings(settings)
    return HttpExotelGateway(config=config, config_errors=errors)
