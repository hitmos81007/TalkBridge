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
uv run pytest -v
```

## Database Migrations (PostgreSQL + Alembic)

The database schema strictly adheres to Document 05 (`app_devices`, `device_push_tokens`, `user_preferences`, `call_sessions`, `call_events`, `webhook_events`).

### 1. Configure DATABASE_URL in `.env`
Set `DATABASE_URL` in `services/backend/.env` using the PostgreSQL URI format:
```bash
DATABASE_URL=postgresql+psycopg://postgres:[YOUR-PASSWORD]@db.[PROJECT-REF].supabase.co:5432/postgres
```
*Note: In the Supabase Dashboard, find this under **Project Settings -> Database -> Connection string -> URI** (select "Transaction pooler" or "Direct connection" with mode=Session/Transaction).*

### 2. Migration Commands
```bash
# Generate offline SQL preview (does not require live DB)
uv run alembic upgrade --sql base:001_initial_schema

# Apply migrations online to live PostgreSQL
uv run alembic upgrade head

# Roll back migration on disposable database
uv run alembic downgrade -1
```

