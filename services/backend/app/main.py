"""
TalkBridge API Control Plane Entrypoint.
Initializes FastAPI, middleware, routers, logging, and error handlers.
"""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.router import api_router
from app.api.routes.health import router as health_router
from app.core.config import get_settings
from app.services.worker_manager import get_default_worker_coordinator

# Initialize application settings
settings = get_settings()

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("talkbridge.backend")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan context for startup and clean worker teardown."""
    logger.info("Starting %s v%s in [%s] mode", settings.PROJECT_NAME, settings.VERSION, settings.ENVIRONMENT)
    logger.debug("Active configuration: %s", settings.safe_summary())
    yield
    await get_default_worker_coordinator().stop_all()
    logger.info("Shutting down %s", settings.PROJECT_NAME)


def create_application() -> FastAPI:
    """Application factory for TalkBridge FastAPI control plane."""
    current_settings = get_settings()

    app = FastAPI(
        title=current_settings.PROJECT_NAME,
        version=current_settings.VERSION,
        description="TalkBridge Hybrid Real-Time Telephone-Call Translation API",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # CORS Middleware with restricted development origins (never wildcard '*')
    app.add_middleware(
        CORSMiddleware,
        allow_origins=current_settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    # Global Exception Handlers for structured JSON responses
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        first_error = errors[0] if errors else {}
        loc = first_error.get("loc", [])
        field = str(loc[-1]) if loc else None
        msg = first_error.get("msg", "Validation error")
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": msg,
                    "field": field,
                }
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def starlette_http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": f"HTTP_{exc.status_code}",
                    "message": exc.detail,
                }
            },
            headers=exc.headers,
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": f"HTTP_{exc.status_code}",
                    "message": exc.detail,
                }
            },
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "Unhandled server exception on %s: %s",
            request.url.path,
            str(exc),
            exc_info=not current_settings.is_production,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "An internal error occurred. Please try again later.",
                }
            },
        )

    # Root endpoint for basic service verification
    @app.get("/", tags=["Root"])
    async def get_root() -> dict:
        return {
            "name": current_settings.PROJECT_NAME,
            "version": current_settings.VERSION,
            "status": "online",
            "docs": "/docs",
        }

    # Mount health router at root for GET /health and GET /health/ready
    app.include_router(health_router)

    # Mount versioned API router under both /v1 and /api/v1 (e.g. POST /v1/devices/register)
    app.include_router(api_router, prefix="/v1")
    app.include_router(api_router, prefix=current_settings.API_V1_PREFIX)

    return app


app = create_application()
