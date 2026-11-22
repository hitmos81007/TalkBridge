# TalkBridge Backend Service

FastAPI control plane for the TalkBridge telephone-call translation system.

## Setup & Running Locally

Ensure Python 3.12 is available.

```bash
# Sync dependencies
uv sync

# Run the development server
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Run automated tests
uv run pytest
```
