"""Central API router aggregating modular endpoints."""

from fastapi import APIRouter

from app.api.routes import calls, devices, health, internet_calls, webhooks

api_router = APIRouter()

# Register modular routes
api_router.include_router(health.router)
api_router.include_router(devices.router)
api_router.include_router(calls.router)
api_router.include_router(internet_calls.router)
api_router.include_router(webhooks.router)
