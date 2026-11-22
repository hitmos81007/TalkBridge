"""Health and readiness route handlers."""

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.health import HealthResponse, ReadinessResponse

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Process Health Check",
    description="Returns the operating status of the TalkBridge FastAPI process.",
)
async def get_health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """
    Process health probe.
    Does NOT assert connection to LiveKit, Exotel, or PostgreSQL.
    """
    return HealthResponse(
        status="ok",
        service="talkbridge-backend",
        version=settings.VERSION,
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Process Readiness Probe",
    description="Returns readiness information distinguishing process health from external dependencies.",
)
async def get_readiness(settings: Settings = Depends(get_settings)) -> ReadinessResponse:
    """
    Process readiness probe.
    Explicitly reports external infrastructure state without failing local process health.
    """
    deps = {
        "database": "configured" if settings.DATABASE_URL else "not_configured",
        "livekit": "configured" if (settings.LIVEKIT_URL and settings.LIVEKIT_API_KEY) else "not_configured",
        "exotel": "configured" if (settings.EXOTEL_ACCOUNT_SID and settings.EXOTEL_API_KEY) else "not_configured",
    }
    return ReadinessResponse(
        status="ready",
        service="talkbridge-backend",
        version=settings.VERSION,
        dependencies=deps,
    )
