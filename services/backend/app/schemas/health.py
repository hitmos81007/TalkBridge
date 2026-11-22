"""Pydantic schemas for health and diagnostics endpoints."""

from typing import Dict
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Schema for process health check response."""
    status: str = Field(default="ok", description="Overall health status of the service process")
    service: str = Field(default="talkbridge-backend", description="Service identifier")
    version: str = Field(default="0.1.0", description="Service semantic version")


class ReadinessResponse(BaseModel):
    """Schema for process readiness and external dependency connectivity."""
    status: str = Field(default="ready", description="Process execution readiness")
    service: str = Field(default="talkbridge-backend", description="Service identifier")
    version: str = Field(default="0.1.0", description="Service semantic version")
    dependencies: Dict[str, str] = Field(
        default_factory=lambda: {
            "database": "not_configured",
            "livekit": "not_configured",
            "exotel": "not_configured",
        },
        description="Readiness status of external infrastructure integrations",
    )
