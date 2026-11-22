"""Test fixtures for TalkBridge backend test suite."""

from collections.abc import Generator

import pytest
from starlette.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    """Provides a managed TestClient instance with lifespan management."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def clean_settings() -> Generator[Settings, None, None]:
    """Provides fresh settings with cached instance cleared."""
    get_settings.cache_clear()
    settings = get_settings()
    yield settings
    get_settings.cache_clear()
