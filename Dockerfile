FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Install runtime dependencies (curl for HEALTHCHECK).
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv

# Create a non-root user early so all subsequent layers are owned correctly.
RUN useradd --create-home --shell /bin/bash talkbridge

WORKDIR /app

# Install backend dependencies (layer-cached before source copy).
COPY services/backend/pyproject.toml services/backend/uv.lock services/backend/README.md /app/services/backend/
RUN cd /app/services/backend && uv sync --frozen --no-dev

# Install worker dependencies (layer-cached before source copy).
COPY services/worker/pyproject.toml services/worker/uv.lock /app/services/worker/
RUN cd /app/services/worker && uv sync --frozen --no-dev

# Copy application source (secrets must be in .dockerignore, not here).
COPY services/backend /app/services/backend
COPY services/worker /app/services/worker

# Transfer ownership to the non-root user.
RUN chown -R talkbridge:talkbridge /app

USER talkbridge

WORKDIR /app/services/backend

# Default port to 8000 if not specified by Railway/platform.
ENV PORT=8000

EXPOSE 8000

# Liveness probe: hit the health endpoint; fail container if it returns non-2xx.
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/health || exit 1

# Single worker process required for InProcessWorkerCoordinator shared state.
CMD ["sh", "-c", "uv run uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
