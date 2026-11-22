# TalkBridge Backend Service

FastAPI control plane for the TalkBridge hybrid real-time telephone-call translation system.

---

## 1. Prerequisites & Environment Setup

Ensure Python 3.12 is available on your machine:
```powershell
python --version
# Should output Python 3.12.x
```

Install `uv` (if not already installed):
```powershell
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Synchronize the isolated virtual environment from the locked dependency specifications:
```powershell
cd services/backend
uv sync
```

---

## 2. Configuration (`.env`)

Copy `.env.example` to `.env` in `services/backend/`:
```powershell
Copy-Item .env.example .env
```

To enable live PostgreSQL database connectivity (e.g., Supabase):
```bash
DATABASE_URL=postgresql+psycopg://postgres:[PASSWORD]@db.[PROJECT-REF].supabase.co:5432/postgres
```
*Note: If your database password contains special characters (such as `@`, `[`, `]`, `#`), percent-encode them (e.g., `@` becomes `%40`).*

---

## 3. Running the Development Server

Start the FastAPI application with auto-reload:
```powershell
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- **Health Probe:** `http://127.0.0.1:8000/health`
- **Readiness Probe:** `http://127.0.0.1:8000/health/ready`
- **Interactive Swagger Docs:** `http://127.0.0.1:8000/docs`
- **OpenAPI 3.1.0 Specification:** `http://127.0.0.1:8000/openapi.json`

---

## 4. Code Quality & Formatting (Ruff)

Lint the codebase:
```powershell
uv run ruff check .
```

Auto-fix safe lint violations:
```powershell
uv run ruff check --fix .
```

Check code formatting:
```powershell
uv run ruff format --check .
```

Format code:
```powershell
uv run ruff format .
```

---

## 5. Automated Testing (Pytest)

### Credential-Independent Unit Tests
Runs all unit, schema, and model tests without requiring live PostgreSQL credentials:
```powershell
uv run pytest -v -m "not integration"
```

### Full Test Suite (Including Live PostgreSQL Integration)
Runs all 39 tests against the configured development database:
```powershell
uv run pytest -v
```

---

## 6. Database Migrations (Alembic)

Alembic manages the six core database tables (`app_devices`, `device_push_tokens`, `user_preferences`, `call_sessions`, `call_events`, `webhook_events`) and Row Level Security (RLS).

```powershell
# Preview static SQL migration without executing against a live database
uv run alembic upgrade --sql base:head

# Apply migrations forward to the live PostgreSQL database
uv run alembic upgrade head

# Inspect current applied revision in the live database
uv run alembic current

# Create a new migration revision
uv run alembic revision -m "description_of_change"
```

---

## 7. Windows Troubleshooting Guide

1. **Script Execution Policy Error (`PSSecurityException`):**
   Run PowerShell with:
   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   ```
2. **Port 8000 Already in Use:**
   Identify and terminate the listening process:
   ```powershell
   netstat -ano | findstr :8000
   Stop-Process -Id <PID> -Force
   ```
   Or start Uvicorn on an alternative port (e.g., `--port 8008`).
3. **Loopback AnyIO / Socket Hangs:**
   On Windows sandbox environments, loopback socket communication requires standard network privileges. Ensure commands running async event loops or live sockets run unsandboxed.
