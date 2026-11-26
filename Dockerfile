FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv

WORKDIR /app

# Install backend dependencies
COPY services/backend/pyproject.toml services/backend/uv.lock /app/services/backend/
RUN cd /app/services/backend && uv sync --frozen --no-dev

# Install worker dependencies
COPY services/worker/pyproject.toml services/worker/uv.lock /app/services/worker/
RUN cd /app/services/worker && uv sync --frozen --no-dev

# Copy application source
COPY services/backend /app/services/backend
COPY services/worker /app/services/worker

WORKDIR /app/services/backend

EXPOSE 8000

# Single worker process required for InProcessWorkerCoordinator
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
