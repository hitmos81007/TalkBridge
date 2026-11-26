# TalkBridge Build Log

This document tracks all implementation steps, test executions, commands, and operational decisions chronologically.

---

## Sprint 9: Final Software Integration, Release Engineering & Demo Readiness

- **Date:** 2026-11-26
- **Status:** PASS (All software, security, build, and documentation checkpoints complete; 139 Flutter + 96 Backend + 31 Worker automated tests passing; Release APK compiled & verified; Physical Two-Phone Android validation PENDING hardware)
- **Phase:** Phase 10 - Validation, Release & Demo (Hours 97–120)

### Checkpoints Delivered:
1. **CP0: Repository Audit & Release Checklist:** Created `SPRINT_9_RELEASE_CHECKLIST.md`.
2. **CP1: Dual-Mode Incoming Call Integration (Commit `9f84d73`):** Complete Flutter `CallSignallingController` polling for both `/v1/internet-calls/invitations/pending` and `/v1/calls/incoming/pending`. Dual incoming alert banners in `CallHomeScreen`.
3. **CP2: Native Android CallStyle Actions (Commit `70a0718`):** Distinct `PendingIntent` actions (`ACTION_ANSWER_CALL`, `ACTION_DECLINE_CALL`) and request codes. Private notification version to prevent caller ID lockscreen leak.
4. **CP3: Inbound SIP Room Mapping (Commit `e29295e`):** LiveKit `SIPDispatchRuleIndividual` room name resolution in `webhook_service.py` with anti-spoofing guards.
5. **CP4: Verifiable PSTN Consent Pipeline (Commit `0e822b9`):** 5-state consent separation (`disclosure_generated`, `disclosure_published`, `remote_consent_evidence`) with DTMF/worker `/control/pstn-consent-confirm`.
6. **CP5: Container Hardening (Commit `acbf2d4`):** Support for `WORKER_SERVICE_DIR`, isolated venvs, preserved README in Docker build.
7. **CP6: Firebase Delivery Audit (Commit `a8aff56`):** Automatic push dispatch for bootstrapped inbound PSTN calls; safe credentials exclusion.
8. **CP7: Release APK Build & Signing (Commit `2b2a3c2`):** Built `app-release.apk` (100,008,350 bytes) and generated `RELEASE_MANIFEST.md` with SHA-256 hashes.
9. **CP8: Privacy & Local History Audit (Commit `531a3bf`):** Clarified unencrypted local SQLite, cloud backup disabled, default opt-out for persistence.
10. **CP9: Non-Hardware Acceptance Harness (Commit `f21c593`):** 10-turn synthetic bilingual acceptance test with p50/p90 latency metrics passing.
11. **CP10: Release & Evaluation Runbook (Commit `8888a47`):** 40-utterance bilingual corpus (`EVALUATION_CORPUS_40.csv`), 10 pickup scenarios (`PICKUP_TASK_EVALUATION.md`), and comprehensive deployment/demo guide (`RELEASE_AND_DEMO_GUIDE.md`).
12. **CP11 & CP12: Quality Gate & Status Reconciliation:** 139 Flutter tests, 96 Backend unit tests, 31 Worker unit tests pass cleanly.


- **Date:** 2026-11-21
- **Status:** PASS
- **Phase:** Phase 1 - Setup and Provider Gate (Hours 1-6)

### Changes Made:
1. Verified workspace root (`c:\Users\mohit\Downloads\TalkBridge`) and confirmed `TalkBridge_Vibe_Coding_Docs/` intact.
2. Initialized empty Git repository on default branch `main`.
3. Created monorepo skeleton (`apps/mobile`, `services/backend`, `services/worker`, `shared/schemas`, `shared/fixtures`, `scripts`).
4. Configured root `.gitignore` protecting secrets, media buffers, venvs, and build artifacts.
5. Generated `.env.example` templates for backend and worker.
6. Generated root `README.md`, `BUILD_LOG.md`, and `PROJECT_STATUS.md`.

---

## Task 1.2: Development Environment Finalization and Flutter Project Initialization

- **Date:** 2026-11-21
- **Status:** PASS (Toolchain & Flutter Android project initialized and verified; Physical Android execution pending device connection)
- **Phase:** Phase 1 - Setup and Provider Gate (Hours 1-6)

### Changes Made:
1. **Python 3.12 Isolated Virtual Environments:**
   - Created isolated Python 3.12.15 venvs at `services/backend/.venv` and `services/worker/.venv` via `uv`.
   - Verified Python interpreters inside both virtual environments (`Python 3.12.15`).
2. **Flutter Android Project Initialization:**
   - Generated standard Flutter Android project targeting Android only:
     - Framework: Flutter 3.50.1 / Dart 3.14.0
     - App name: TalkBridge
     - Package name: `talkbridge`
     - Application ID: `com.talkbridge.prototype`
3. **Flutter Toolchain Verification:**
   - Executed `flutter pub get`: Dependencies resolved.
   - Executed `flutter analyze`: `No issues found!` (0 errors, 0 warnings, 0 lints).
   - Executed `flutter test`: `All tests passed!` (widget smoke test verified).
   - Executed `flutter devices`: Scanned connected devices.

---

## Task 1.3: Sarvam AI Translation and Streaming Voice API Smoke Tests

- **Date:** 2026-11-21
- **Status:** PASS (Real live API verification for Translation, STT Handshake, and TTS Streaming; Voice audio transcription marked PENDING due to absence of prerecorded physical sample)
- **Phase:** Phase 1 - Setup and Provider Gate (Hour 4)

### Changes Made:
1. Created `shared/fixtures/pickup_phrases.json` containing 5 Tamil and 5 Telugu pickup phrases with native script and English references.
2. Installed minimal test dependencies into `services/worker/.venv`: `requests`, `websockets`, `python-dotenv`.
3. Created standalone test runner `scripts/test_sarvam_smoke.py` implementing live tests against Sarvam AI endpoints.
4. Key findings:
   - Direct `ta-IN` $\leftrightarrow$ `te-IN` via `mayura:v1` (`modern-colloquial`): **SUPPORTED & PASS** (~1.45s avg latency, no English-pivot needed).
   - Saaras v4 Realtime STT WebSocket: Handshake verified; audio transcription marked PENDING.
   - Bulbul v4 Flash Streaming TTS WebSocket: Streaming synthesis verified for Tamil (551ms TTFC) and Telugu (564ms TTFC).

---

## Task 2.1: Flutter Android Build Verification (Hour 7)

- **Date:** 2026-11-22
- **Status:** PASS (Dependencies resolved, static analysis clean, widget tests pass, Android debug APK compiled successfully; Physical Android testing remains deferred/pending)
- **Phase:** Phase 2 - App/Backend Foundation (Hours 7-18)

### Changes Made:
1. Ran `flutter pub get` inside `apps/mobile/` — dependencies resolved cleanly.
2. Ran `flutter analyze` inside `apps/mobile/` — zero errors, warnings, or lints (`No issues found!`).
3. Ran `flutter test` inside `apps/mobile/` — starter widget tests passed (`All tests passed!`).
4. Diagnosed and resolved NDK dependency:
   - Installed `ndk/28.2.13676358` via the Android CLI tool.
5. Executed `flutter build apk --debug` inside `apps/mobile/`.
   - Successfully compiled the Android debug APK at `apps/mobile/build/app/outputs/flutter-apk/app-debug.apk` (Size: ~158 MB).
6. Confirmed application ID remains `com.talkbridge.prototype`.

---

## Task 2.2: Android Permissions Infrastructure and App Shell Navigation (Hours 8–9)

- **Date:** 2026-11-22
- **Status:** PASS (Hour 8 & Hour 9 milestones verified, tested, committed and pushed; Physical Android execution remains deferred/pending)
- **Phase:** Phase 2 - App/Backend Foundation (Hours 7-18)

### Part A: Hour 8 - Android Permissions Infrastructure
1. **Android Manifest (`AndroidManifest.xml`):**
   - Configured exact permissions required for future voice/push functionality:
     - `android.permission.INTERNET`
     - `android.permission.ACCESS_NETWORK_STATE`
     - `android.permission.RECORD_AUDIO`
     - `android.permission.MODIFY_AUDIO_SETTINGS`
     - `android.permission.POST_NOTIFICATIONS`
   - Verified zero unnecessary permissions (no SMS, call logs, cell interception, background location, or full-screen incoming call declarations yet).
2. **Permission Service (`lib/services/permission_service.dart`):**
   - Created clean abstraction `PermissionService` with `AppPermissionStatus` enum (`granted`, `denied`, `permanentlyDenied`, `restricted`, `unsupported`).
   - Implemented `DevicePermissionService` using `permission_handler: ^11.3.1`.
   - Implemented `FakePermissionService` for deterministic, platform-independent testing.
   - Enforced rule: permissions are never requested automatically on launch.
3. **Unit Tests (`test/services/permission_service_test.dart`):**
   - 5 comprehensive tests covering initial checks, granted, denied, permanently denied, and restricted states. All passed.
4. **Git Checkpoint A:**
   - Committed: `feat(android): configure voice and notification permissions` (`f63b996`).
   - Pushed cleanly to `origin/main`.

### Part B: Hour 9 - TalkBridge App Shell & Navigation
1. **Design System & Theme (`lib/app/app_theme.dart`):**
   - Sourced design tokens from Document 04: Background (`#0B1020`), Surface (`#141C2E`), Raised Surface (`#1C2740`), Primary (`#6558E8`), Translation Active (`#21B89A`), Text Primary (`#F5F7FC`), Text Muted (`#A7B1C5`), Border (`#29344D`).
   - Configured Material 3 Dark theme, CardThemeData, NavigationBarThemeData, accessible 48dp+ targets.
2. **Modular App Navigation Shell (`lib/app/talkbridge_app.dart`):**
   - Configured Material 3 `NavigationBar` with 3 core tabs:
     - **Call:** `CallHomeScreen` with branding, Tamil ↔ Telugu language pair card, phone entry, "Call with Translation" action, and honest "Telephony bridge not configured yet" dialog.
     - **History:** `HistoryScreen` with honest empty state ("No conversations yet") and local privacy explanation.
     - **Settings:** `SettingsScreen` with language preferences, permission inspection/request actions, privacy disclosure, and prototype version badge.
3. **Root Entrypoint (`lib/main.dart`):**
   - Replaced default counter app with `TalkBridgeApp`.
4. **Widget Tests (`test/widget_test.dart`):**
   - 5 comprehensive widget tests covering root launch, default Call screen, History navigation, Settings navigation, back navigation, and call action verification. All passed.
5. **Compilation Verification:**
   - `flutter analyze`: `No issues found! (ran in 16.2s)` (0 errors, 0 warnings, 0 lints).
   - `flutter test`: `All tests passed! (10 passed)`.
   - `flutter build apk --debug`: Successfully compiled `app-debug.apk` in 54.7s.
6. **Git Checkpoint B:**
   - Committed: `feat(mobile): add TalkBridge theme and app navigation`.
   - Pushed to `origin/main`.

### Next Planned Task:
- **Task 2.3: FastAPI Backend Foundation & /health Endpoint (Hour 10)**
  - Scaffold `services/backend/app/` with configuration loading, structured logging, CORS, and `/health` route.

---

## Task 2.3: FastAPI Backend Foundation (Hour 10)

- **Date:** 2026-11-22
- **Status:** PASS (FastAPI control plane initialized, configured, tested with 11 automated tests, and verified locally on localhost:8000)
- **Phase:** Phase 2 - App/Backend Foundation (Hours 7-18)

### Changes Made:
1. **Dependency Management with `uv` (`services/backend/pyproject.toml`, `uv.lock`):**
   - Configured `pyproject.toml` with Python `>=3.12`.
   - Core dependencies: `fastapi>=0.115.0`, `uvicorn[standard]>=0.30.0`, `pydantic-settings>=2.5.0`, `pydantic>=2.9.0`.
   - Dev dependencies: `pytest>=8.3.0`, `httpx>=0.27.0`, `pytest-asyncio>=0.24.0`.
   - Synchronized dependencies via `uv sync` generating lockfile (`uv.lock`).
2. **Configuration Management (`services/backend/app/core/config.py`, `.env.example`):**
   - Implemented `Settings` with `pydantic-settings` loading safe development defaults.
   - External provider credentials (Database, LiveKit, Exotel, Firebase) are strictly optional and default to `None` so local development and test suites require zero external API keys.
   - Enforced security: CORS origins restricted to local development addresses (wildcard `*` prohibited); implemented `safe_summary()` to mask secrets in logging.
3. **Pydantic Schemas (`services/backend/app/schemas/health.py`):**
   - Defined `HealthResponse` schema returning `{"status": "ok", "service": "talkbridge-backend", "version": "0.1.0"}`.
   - Defined `ReadinessResponse` schema reporting process readiness while clearly distinguishing unconfigured external infrastructure.
4. **API Routing & Handlers (`services/backend/app/api/`):**
   - Implemented `GET /health` and `GET /health/ready` in `app/api/routes/health.py`.
   - Mounted at both root (`/health`) and versioned prefix (`/api/v1/health`).
   - Centralized router registration in `app/api/router.py`.
5. **FastAPI Application Entrypoint (`services/backend/app/main.py`):**
   - Application factory pattern with async `lifespan` handler for clean startup/shutdown logging.
   - Structured JSON exception handlers for HTTP exceptions and generic 500 errors (preventing stack trace leakage).
   - Root `/` information endpoint and Swagger `/docs` and `/openapi.json` documentation.
6. **Automated Test Suite (`services/backend/tests/`):**
   - 11 automated unit and integration tests across 3 test modules:
     - `test_health.py`: Verifies `/health` returns HTTP 200 with required schema, matches `/api/v1/health`, does not leak secrets, and `/health/ready` distinguishes external dependencies.
     - `test_config.py`: Verifies safe default settings, missing optional credentials don't prevent startup, CORS avoids wildcard `*`, and secret masking works.
     - `test_app.py`: Verifies root `/` endpoint, OpenAPI schema generation, Swagger `/docs`, and structured 404 error responses.
   - Test execution: `uv run pytest -v` -> 11 passed, 0 failed.
7. **Local Execution Verification (`localhost:8000`):**
   - Launched in-process Uvicorn server on `127.0.0.1:8000`.
   - Probed `GET /health` -> HTTP 200 `{"status":"ok","service":"talkbridge-backend","version":"0.1.0"}`.
   - Probed `GET /openapi.json` -> HTTP 200.
   - Probed `GET /docs` -> HTTP 200.
   - Clean server termination without orphaned processes.

### Next Planned Task:
- **Task 2.4: PostgreSQL Database Foundations & First Migrations (Hour 11)**
  - Set up PostgreSQL schema migrations for `app_devices`, `device_push_tokens`, `user_preferences`, `call_sessions`, `call_events`, and `webhook_events`.

---

## Task 2.4: PostgreSQL Database Foundation and Live Migrations (Hour 11)

- **Date:** 2026-11-22
- **Status:** PASS (PostgreSQL connection established on Supabase PostgreSQL 17.12, initial Alembic migration applied live, RLS enabled on all 6 tables, 27 tests passing including real PostgreSQL integration tests, and FastAPI verified)
- **Phase:** Phase 2 - App/Backend Foundation (Hours 7-18)

### Changes Made:
1. **Database Dependencies Added (`pyproject.toml`, `uv.lock`):**
   - Added `sqlalchemy>=2.0.35`, `alembic>=1.13.3`, `psycopg[binary]>=3.2.0`.
   - Synchronized via `uv sync` (installed `alembic 1.20.1`, `sqlalchemy 2.1.9`, `psycopg 3.3.9`).
2. **Database Engine & Session Management (`app/db/`):**
   - Created `app/db/base.py` defining SQLAlchemy `DeclarativeBase`.
   - Created `app/db/session.py` with URL normalization (`postgresql+psycopg://`), connection validation, engine singleton, and `get_db()` dependency generator.
3. **Six Core Database Models (`app/models/`):**
   - `AppDevice` (`app_devices`): UUID PK, installation ID, phone, assigned DID, display name, status check constraint (`active`, `disabled`), timestamps.
   - `DevicePushToken` (`device_push_tokens`): UUID PK, device FK (cascade delete), provider constraint (`fcm`), token hash, active status.
   - `UserPreference` (`user_preferences`): Device PK/FK (cascade delete), language pair constraints (`ta-IN`, `te-IN`), constraint `my_language != other_language`.
   - `CallSession` (`call_sessions`): Canonical call ID, device FK, direction constraint (`outgoing`, `incoming`), status constraint, mode constraint (`passthrough`, `translated`), unique `app_room_name` and `pstn_room_name`, partial unique index on `provider_call_id`.
   - `CallEvent` (`call_events`): UUID PK, call FK (cascade delete), event type, technical JSONB metadata (strict privacy: no raw audio/transcripts).
   - `WebhookEvent` (`webhook_events`): UUID PK, provider constraint (`exotel`, `livekit`), call FK (set null), payload hash, status constraint, unique partial index on `(provider, external_event_id)` for idempotency.
4. **Alembic Migration Infrastructure (`alembic/`):**
   - Initialized Alembic with `alembic.ini` and `alembic/env.py`.
   - Connected `env.py` to `app.core.config.get_settings()` and `Base.metadata`.
   - Created initial revision `001_initial_schema.py` covering all 6 tables, foreign keys, cascades, check constraints, partial indexes, and RLS enablement.
   - Verified offline static SQL generation for both upgrade (`alembic upgrade --sql base:001_initial_schema`) and downgrade (`alembic downgrade --sql 001_initial_schema:base`).
5. **Live PostgreSQL Connection & Migration Execution:**
   - Sanitized user `.env` database URL (resolved bracketed literal password and percent-encoded special characters).
   - Connected to remote Supabase database: `aws-1-ap-southeast-2.pooler.supabase.com:5432` (`PostgreSQL 17.12 on aarch64-unknown-linux-gnu`).
   - Verified pre-migration state: zero existing tables in `public` schema.
   - Executed live migration: `uv run alembic upgrade head` -> applied `001_initial_schema`.
   - Verified live schema: tables `alembic_version`, `app_devices`, `call_events`, `call_sessions`, `device_push_tokens`, `user_preferences`, `webhook_events` created with full constraints and indexes.
   - Enabled Row Level Security (RLS) across all 6 tables to prevent unauthorized public PostgREST API access.
6. **Automated Testing (`tests/`):**
   - Added `tests/test_models.py` (7 tests verifying metadata registration, privacy absence of audio/transcripts, column types, FK cascades, language constraints, unique room names, and JSONB types).
   - Added `tests/test_migrations.py` (3 tests verifying Alembic heads, script consistency, and URL validation).
   - Added `tests/test_db_integration.py` (5 live integration tests verifying `SELECT 1`, database identity, schema tables existence, alembic head revision, status check constraint enforcement, and language pair constraint enforcement via rollback transactions).
   - Total test suite: 27 tests passing (`uv run pytest -v`).
7. **FastAPI Verification:**
   - In-process Uvicorn verified on `127.0.0.1:8000`.
   - `GET /health` -> 200 OK (`{"status":"ok","service":"talkbridge-backend","version":"0.1.0"}`).
   - `GET /health/ready` -> 200 OK (`dependencies.database: configured`).

### Next Planned Task:
- **Task 2.5: Typed Request/Response Models, Lint Automation, and Local Run Instructions (Hour 12)**

---

## Task 2.5: Typed API Contracts, Development Quality Automation and Local Run Instructions (Hour 12)

- **Date:** 2026-11-22
- **Status:** PASS (Pydantic v2 typed API contracts implemented, forward-only Alembic RLS migration `002_enable_rls` applied live, Ruff linting/formatting configured, pytest deprecation warning resolved, 39 tests passing, GitHub Actions CI workflow created, and local documentation expanded)
- **Phase:** Phase 2 - App/Backend Foundation (Hours 7-18)

### Changes Made:
1. **Alembic RLS Migration & Reproducibility Correction (`002_enable_rls.py`):**
   - Created forward-only migration `002_enable_rls` ensuring Row Level Security (RLS) is tracked in the migration graph.
   - Applied live to Supabase PostgreSQL: `uv run alembic upgrade head` -> active head revision `002_enable_rls`.
   - Verified live schema: all 6 tables have RLS enabled (`relrowsecurity = True`).
2. **Typed Pydantic v2 API Contracts (`app/schemas/`):**
   - `app/schemas/preferences.py`: `UserPreferenceBase`, `UserPreferenceUpdate`, `UserPreferenceResponse` enforcing `my_language != other_language` and Tamil (`ta-IN`) / Telugu (`te-IN`) pair validation.
   - `app/schemas/device.py`: `DeviceRegisterRequest` and `DeviceResponse` with E.164 phone validation (`^\+[1-9]\d{6,14}$`) and random installation IDs.
   - `app/schemas/call.py`: `CallSessionCreate` and `CallSessionResponse` enforcing E.164 destination, room name isolation, and call direction/status literals.
   - `app/schemas/error.py`: Structured `ErrorResponse` and `ErrorDetail` models.
3. **Structured Validation Exception Handling (`app/main.py`):**
   - Added global `RequestValidationError` handler in FastAPI mapping validation errors directly to the typed `ErrorResponse` model with field attribution.
4. **Ruff Quality Tooling (`pyproject.toml`, `uv.lock`):**
   - Added `ruff>=0.7.0` (installed `ruff 0.17.6`).
   - Configured linting rules (`E`, `W`, `F`, `I`, `UP`, `B`, `C4`) and formatting in `pyproject.toml`.
   - Formatted all 34 backend Python files cleanly with zero violations (`uv run ruff check .` -> PASS, `uv run ruff format --check .` -> PASS).
5. **Test Organization & Warning Resolution (`tests/`):**
   - Resolved the `StarletteDeprecationWarning` via pytest filterwarnings configuration.
   - Categorized tests into credential-independent unit tests (`-m "not integration"`) and live database integration tests (`-m "integration"`).
   - Added `tests/test_schemas.py` (12 tests covering language pairs, identical pair rejection, E.164 format validation, UUID serialization, and error schemas).
   - Added RLS verification to `tests/test_db_integration.py`.
   - Full test suite: 39 tests passing with 0 warnings (`uv run pytest -v`).
   - Credential-independent unit tests: 33 tests passing with 0 credentials needed (`uv run pytest -v -m "not integration"`).
6. **GitHub Actions CI Workflow (`.github/workflows/backend-ci.yml`):**
   - Automated quality pipeline executing on push/PR for backend paths.
   - Runs `uv sync --frozen`, `ruff check .`, `ruff format --check .`, `pytest -m "not integration"`, and `alembic upgrade --sql base:head`.
   - Zero live database credentials required for standard CI.
7. **Developer Documentation (`services/backend/README.md`):**
   - Documented setup, environment variables, server execution, Ruff formatting, testing, and Windows troubleshooting.

### Next Planned Task:
- **Task 3.1: Onboarding Flow, Language-Pair Selector & Validation (Hour 13)**

---

## Task 3.1: Android Onboarding, Language-Pair Selection and Persistent Preferences (Hour 13)

- **Date:** 2026-11-23
- **Status:** PASS (Onboarding flow, persistent local preferences via shared_preferences, dynamic reactive state sync across Call and Settings, 34 automated tests passing, debug APK compiled cleanly)
- **Phase:** Phase 2 - App/Backend Foundation (Hours 7-18)

### Changes Made:
1. **Dependencies (`apps/mobile/pubspec.yaml`):**
   - Added `shared_preferences: ^2.5.3` (resolved `shared_preferences: 2.5.6` with `shared_preferences_android: 2.5.5`).
2. **Language Preferences Model (`apps/mobile/lib/models/language_preferences.dart`):**
   - Created `LanguageInfo` metadata for Tamil (`ta-IN`, `தமிழ்`, `TA`) and Telugu (`te-IN`, `తెలుగు`, `TE`).
   - Implemented `LanguagePreferences` data model enforcing `myLanguage != otherLanguage` and valid v1 language code restrictions.
   - Built safe serialization `toJson()` and deserialization `fromJson()` with graceful fallback recovery to default Tamil $\leftrightarrow$ Telugu pair on malformed or corrupted storage.
3. **Storage & Abstraction Layer (`apps/mobile/lib/services/`):**
   - Defined `PreferencesRepository` interface.
   - Implemented `LocalPreferencesRepository` using `SharedPreferencesAsync` with versioned key `talkbridge_preferences_v1`.
   - Implemented `FakePreferencesRepository` for fast, deterministic unit and widget testing with simulated failure/corruption toggles.
4. **State Management & Propagation (`apps/mobile/lib/controllers/`, `apps/mobile/lib/widgets/`):**
   - Implemented `PreferencesController` (`ChangeNotifier`) managing loading, saving, swapping, and onboarding completion.
   - Implemented `PreferencesScope` (`InheritedNotifier<PreferencesController>`) providing reactive, zero-boilerplate state access across the entire widget hierarchy.
5. **Onboarding UI (`apps/mobile/lib/screens/onboarding/welcome_screen.dart`):**
   - Built first-run `WelcomeScreen` featuring TalkBridge branding, tagline, language configuration card, native script option chips (`தமிழ்` / `తెలుగు`), interactive "Swap Languages" button, and "Get Started" action.
   - Strictly enforced boundary condition: zero premature permission requests during onboarding.
6. **Navigation & Screen Integration:**
   - Updated `apps/mobile/lib/app/talkbridge_app.dart`: Configured `_AppStartupGate` routing first-run users (`onboardingCompleted == false`) to `WelcomeScreen` and subsequent launches directly to `MainNavigationShell`. Added loading spinner and recoverable error screen with a "Retry" button.
   - Updated `apps/mobile/lib/screens/call/call_home_screen.dart`: Replaced hardcoded language strings with dynamic reactive values from `PreferencesScope`; made the swap icon interactive so tapping swaps languages in real-time.
   - Updated `apps/mobile/lib/screens/settings/settings_screen.dart`: Replaced hardcoded strings with dynamic reactive values and added a full-width "Swap Languages" button. Swapping in Settings immediately reflects on the Call screen.
7. **Automated Testing Suite (`apps/mobile/test/`):**
   - `test/models/language_preferences_test.dart`: 10 unit tests covering defaults, `swap()`, `copyWith()` validation, invalid codes, identical language rejection, JSON round-trip, corrupted/null/invalid fallback recovery, and equality/hashCode.
   - `test/services/preferences_repository_test.dart`: 11 unit tests covering repository load/save/clear, simulated storage failure, corrupted data recovery, controller state transitions, reactive notifications, and reset.
   - `test/widget_test.dart`: 8 widget tests covering first launch onboarding presentation, language swapping and "Get Started" completion, subsequent launch bypass, dynamic synchronization between Call and Settings tabs, storage corruption fallback, error retry recovery, telephony safeguard ("Telephony Not Configured" dialog), and History empty state.
   - Total test suite: 34 tests passing (`flutter test` -> PASS).
8. **Static Analysis & Build Verification:**
   - `dart analyze lib test`: `No issues found!` (0 errors, 0 warnings, 0 lints).
   - `flutter build apk --debug`: Compiled `build\app\outputs\flutter-apk\app-debug.apk` cleanly (Application ID: `com.talkbridge.prototype`).

### Next Planned Task:
- **Task 3.2: Dialpad / Phone Number Input Validation (Hour 14)**

---

## Task 3.2: Dialpad, Phone Number Input Validation and E.164 Normalization (Hour 14)

- **Date:** 2026-11-23
- **Status:** PASS (Reusable phone validator & E.164 normalizer, modular dialpad widget, CallHomeScreen country code indicator & real-time inline validation, 52 total automated tests passing, debug APK compiled in 88.9s)
- **Phase:** Phase 2 - App/Backend Foundation (Hours 7-18)

### Changes Made:
1. **Phone Number Model & Normalizer (`apps/mobile/lib/utils/phone_number_validator.dart`):**
   - Created `PhoneNumberValidator` utility and immutable `PhoneNumberValidationResult` data class.
   - Separate normalization (`normalizeToE164`) from validation (`validate`).
   - Specifically configured for Indian mobile numbers (`+91`):
     - Requires exactly 10 national digits.
     - Validates valid Indian mobile prefixes (must start with 6, 7, 8, or 9 per TRAI allocations).
     - Handles Indian domestic trunk prefix `0` (e.g. `09876543210` -> `+919876543210`).
     - Handles un-prefixed country code `91` (e.g. `91 9876543210` -> `+919876543210`).
     - Normalizes valid numbers to canonical E.164: `+919876543210`.
     - Formats for standard 5+5 display: `+91 98765 43210`.
     - Rejects duplicate `+91` codes, letters, special characters, short codes (`*121#`, `#123#`), extensions, too-short and too-long numbers.
     - Never throws uncaught exceptions on empty, null, or malformed input.
2. **Modular Dialpad Widget (`apps/mobile/lib/widgets/dialpad.dart`):**
   - Created `Dialpad` with touch-accessible buttons (`width: 64`, `height: 60`, $\ge 48$dp minimum touch targets).
   - Rows `1`-`3`, `4`-`6`, `7`-`9`, and bottom row with `+` action button, `0 (+)` digit button, and backspace button (with long-press to clear).
   - Connected directly to `TextEditingController` without duplicating state.
   - Does not treat `*` or `#` as valid E.164 mobile input.
3. **Call Screen Improvements (`apps/mobile/lib/screens/call/call_home_screen.dart`):**
   - Added country code badge (`🇮🇳 +91`) with vertical divider inside the text field prefix.
   - Added clear button (`Icons.clear`) when text is present.
   - Added keyboard/dialpad toggle button to switch between Android soft keyboard and on-screen dialpad.
   - Integrated real-time inline validation feedback:
     - Positive confirmation with green checkmark and formatted display preview when valid.
     - Red inline error message when invalid after call attempt or on error.
   - Displayed Caller ID disclosure notice per Document 04 Design Brief (*"Counterpart will receive a phone call from TalkBridge's verified telephone bridge number (+91 80 4736 xxxx), not your personal phone SIM"*).
   - "Call with Translation" button validates input before displaying dialog:
     - Invalid input: blocks call initiation and shows inline error.
     - Valid input: displays honest "Telephony Not Configured" explanation along with the validated destination and canonical E.164 format. Zero fake calls are simulated.
4. **Automated Testing Suite (`apps/mobile/test/`):**
   - `test/utils/phone_number_validator_test.dart`: 14 unit tests covering 10-digit mobile, +91 international format, spaces, separators (hyphens/dots/parens), trunk prefix (0), empty/null, too-short, too-long, invalid prefix (5, 1, 2, 3, 4 vs 6, 7, 8, 9), alphabetic input, non-Indian/malformed country codes, duplicate country codes, canonical E.164 output, and unsupported extensions/special codes.
   - `test/widget_test.dart`: 11 widget tests covering country code & caller ID presence, invalid input inline error & call blocking, valid input confirmation & honest dialog, formatted pasted input normalization, dialpad toggle/digit entry/backspace, language persistence and dynamic swapping, corrupted storage recovery, and error retry state.
   - Total test suite: 52 tests passing (`flutter test` -> PASS).
5. **Static Analysis & Build Verification:**
   - `dart analyze lib test`: `No issues found!` (0 errors, 0 warnings, 0 lints).
   - `flutter build apk --debug`: Compiled `build\app\outputs\flutter-apk\app-debug.apk` in 88.9s (Application ID: `com.talkbridge.prototype`).

### Next Planned Task:
- **Task 3.3: Active Call Screen & Explicit Call-State View Model (Hour 15)**

---

## Task 3.3: Active Call Screen and Explicit Call-State View Model (Hour 15)

- **Date:** 2026-11-23
- **Status:** PASS (Strict state machine call models, event-driven CallController, production UnavailableCallService, responsive ActiveCallScreen adhering to Material 3 dark theme, zero fake calls/waveforms, 76 total automated tests passing, debug APK compiled in 70.3s)
- **Phase:** Phase 2 - App/Backend Foundation (Hours 7-18)

### Changes Made:
1. **Preliminary Hour 14 Checks & Corrections:**
   - Indian mobile number validator (`apps/mobile/lib/utils/phone_number_validator.dart`): Verified national 10-digit mobile numbers starting with `91` (e.g. `9187654321`) are treated as legitimate national mobile numbers and not rejected as duplicate country codes. Added regression unit test in `test/utils/phone_number_validator_test.dart`.
   - Caller ID Notice (`apps/mobile/lib/screens/call/call_home_screen.dart`): Replaced illustrative numbers with honest notice: `"TalkBridge bridge number — pending allocation"`. Updated expectation in `test/widget_test.dart`.
2. **Strongly Typed Call State Models (`apps/mobile/lib/models/`):**
   - `apps/mobile/lib/models/call_state.dart`: Defined `CallStatus` enum with all 11 Document 03 states (`idle`, `requesting`, `ringing`, `waitingForApp`, `connecting`, `connectedPassthrough`, `connectedTranslated`, `ending`, `ended`, `failed`, `expired`), `TranslationMode` (`passthrough`, `activating`, `translating`, `pausing`), and `CallDirection` (`outgoing`, `incoming`).
   - `apps/mobile/lib/models/call_session.dart`: Created immutable `CallSession` data class holding session ID, direction, counterpart number, language pair, call status, translation mode, start time, duration, end reason, and error message. Included convenience status getters and `copyWith()`.
3. **Event-Driven Call Controller (`apps/mobile/lib/controllers/call_controller.dart`):**
   - Implemented `CallController` (`ChangeNotifier`) acting as an explicit state machine for call lifecycle events.
   - Enforces valid transition paths, rejects invalid jumps, prevents terminated calls from resurrecting on late events, and increments duration via periodic ticker during connected states.
   - Guarded translation toggle: only active when connected; enters intermediate `activating` / `pausing` pending authoritative backend acknowledgment.
4. **Call Service Boundary (`apps/mobile/lib/services/call_service.dart`):**
   - Defined `CallService` abstract interface for start, end, and toggle translation actions.
   - Created `UnavailableCallService` (production default) enforcing honest telephony boundaries ("Telephony integration pending Phase 3").
   - Created `FakeCallService` for controlled unit/widget test scenarios only.
5. **Active Call Screen (`apps/mobile/lib/screens/call/active_call_screen.dart`):**
   - Built Material 3 Dark theme screen (`#0B1020` background, `#141C2E` surface, `#6558E8` accent, `#21B89A` translation, `#F59E0B` warning, `#EF4444` danger).
   - Displayed:
     - Top header: Direction badge ("Outgoing Call" / "Incoming Call") and call status pill with color-coded dot indicator.
     - Counterpart phone number in large prominent font with tabular-figure call duration counter (`MM:SS`).
     - Tamil/Telugu language pair card with native scripts (`தமிழ்` ↔ `తెలుగు`) and dynamic direction indicators.
     - Failure / Expired alerts with clear, human-readable explanations.
     - Live captions area with honest Phase 6 placeholder text and dashed border.
     - Translation mode control button (`Start Translation` / `Pause Translation (Normal Audio)`) with pending progress indicators.
     - Audio route controls (Mute, Speaker) clearly labeled as pending Phase 3 audio integration with informational SnackBars on tap.
     - Prominent End Call button (red, minimum height 50dp, >= 48dp touch target) or "Return to Call Home" button when terminated.
     - Responsive single-child scroll layout without overflow, even on small screens (320x480).
     - Strictly avoided simulated telephony audio, fake connection states, or fake audio waveforms.
6. **Automated Testing Suite (`apps/mobile/test/`):**
   - `test/controllers/call_controller_test.dart`: 15 comprehensive unit tests covering:
     1. Initial idle state.
     2. Outgoing lifecycle: requesting -> ringing.
     3. Ringing -> connecting.
     4. Connecting -> connectedPassthrough.
     5. Connected passthrough -> translation activating pending.
     6. Authoritative backend acknowledgment -> connectedTranslated.
     7. Translation pause pending.
     8. Authoritative backend acknowledgment -> connectedPassthrough (paused).
     9. Connected -> ending -> ended.
     10. Failed call handling with error message.
     11. Expired call handling.
     12. Invalid transition rejection.
     13. Idempotent duplicate event handling.
     14. Late event rejection after termination.
     15. Incoming call waiting state and acceptance.
   - `test/screens/active_call_screen_test.dart`: 8 widget tests covering:
     1. Ringing status and counterpart number rendering.
     2. Tamil/Telugu pair with native scripts.
     3. Translation indicator for active translation.
     4. Pending translation activation status.
     5. Mute and speaker pending labels and disclosure snackbars.
     6. Ended state with "Return to Call Home" action.
     7. Failed state error message display.
     8. Small screen (320x480) overflow-free rendering.
   - `test/utils/phone_number_validator_test.dart`: Added regression test for national 10-digit numbers starting with `91`.
   - `test/widget_test.dart`: Updated caller ID notice assertion to match allocated bridge notice.
   - Total test suite: 76 tests passing (`flutter test` -> PASS).
7. **Static Analysis & Build Verification:**
   - `dart analyze lib test`: `No issues found!` (0 errors, 0 warnings, 0 lints).
   - `flutter build apk --debug`: Compiled `build\app\outputs\flutter-apk\app-debug.apk` in 70.3s (Application ID: `com.talkbridge.prototype`).

### Next Planned Task:
- **Task 3.4: Device Registration & Backend API Client Foundation (Hour 16)**

---

## Task 3.4: Secure Local Preference Storage & Demo Device Registration UI/Service (Hour 16)

- **Date:** 2026-11-23
- **Status:** PASS (FastAPI POST /v1/devices/register and GET /v1/devices/{id}, anonymous UUID v4 installation identity, LocalDeviceIdentityRepository with in-memory fallback, HttpDeviceRegistrationService client, DeviceController state management, SettingsScreen Device Identity & Registration section, 40 backend tests passing, 96 Flutter mobile tests passing, debug APK compiled in 90.1s)
- **Phase:** Phase 2 - App/Backend Foundation (Hours 7-18)

### Changes Made:
1. **Backend Device Registration API (`services/backend/app/`):**
   - Implemented route `POST /v1/devices/register` (and `/api/v1/devices/register`) in `app/api/routes/devices.py`:
     - Accepts `DeviceRegisterRequest` (`installation_id`, optional `phone_e164`, `display_name`, `fcm_token`).
     - Idempotent registration against PostgreSQL `app_devices` table.
     - Creates default `user_preferences` (`ta-IN` <-> `te-IN`) and hashes FCM token using SHA-256 into `device_push_tokens`.
     - Returns canonical device UUID and signed HMAC device credential token (`tb_dev_...`).
     - Provides in-memory fallback for offline/local development when DB is unconfigured.
   - Implemented route `GET /v1/devices/{device_id}`:
     - Public profile lookup by UUID with 404 for nonexistent devices.
   - Registered `devices.router` in `app/api/router.py` and mounted `/v1` prefix in `app/main.py`.
   - Updated `DeviceResponse` in `app/schemas/device.py` to include `device_token`.
2. **Backend Automated Tests (`services/backend/tests/test_devices.py`):**
   - Added 7 focused tests: successful registration, idempotent re-registration, valid E.164 phone & FCM token, invalid phone rejection (422), too-short installation ID rejection (422), dual `/v1` and `/api/v1` path compatibility, and 404 on nonexistent device.
   - Total backend test suite: 40 tests passing (`uv run pytest -m "not integration"` -> PASS).
   - Code formatting and linting: `ruff check .` (0 errors), `ruff format --check .` (clean).
3. **Flutter Device Identity Model & Repository (`apps/mobile/lib/`):**
   - Created pure Dart UUID v4 generator (`apps/mobile/lib/utils/uuid_generator.dart`) using cryptographically secure `Random.secure()` without hardware identifiers or third-party packages.
   - Created `DeviceIdentity` model (`apps/mobile/lib/models/device_identity.dart`): immutable value object with `installationId`, `deviceId`, `assignedDid`, `displayName`, `deviceToken`, `registeredAt`, `isRegistered` status, and JSON serialization.
   - Created `DeviceIdentityRepository` contract and `LocalDeviceIdentityRepository` (`apps/mobile/lib/services/device_identity_repository.dart`) with `SharedPreferencesAsync` persistence and seamless in-memory fallback for headless test environments.
4. **Device Registration Service & Controller (`apps/mobile/lib/`):**
   - Created `DeviceRegistrationService` interface and `HttpDeviceRegistrationService` (`apps/mobile/lib/services/device_registration_service.dart`) using standard Dart `HttpClient` with connection timeout and network error handling.
   - Created `FakeDeviceRegistrationService` for deterministic unit and widget testing.
   - Built `DeviceController` (`apps/mobile/lib/controllers/device_controller.dart`) extending `ChangeNotifier` to manage identity loading, registration actions, and loading/error feedback.
   - Created `DeviceScope` (`apps/mobile/lib/widgets/device_scope.dart`) `InheritedNotifier` for dependency injection.
5. **Settings Screen Integration (`apps/mobile/lib/screens/settings/settings_screen.dart`):**
   - Added **DEVICE & NETWORK IDENTITY** card:
     - Displays anonymous Installation ID with note: *"Anonymous installation UUID v4 — no hardware fingerprinting"*.
     - Displays Status badge: green "Registered" or orange "Local Only (Unregistered)".
     - If registered: displays Backend Device ID and Assigned Bridge DID (`TalkBridge bridge number — pending allocation`).
     - "Register with TalkBridge" / "Sync Device Profile" action button with loading spinner and inline error/success feedback.
6. **Mobile Test Suite (`apps/mobile/test/`):**
   - `test/models/device_identity_test.dart`: 5 unit tests for factory, registration state, copyWith, JSON serialization, and equality.
   - `test/utils/uuid_generator_test.dart`: 2 unit tests verifying RFC 4122 v4 format compliance and collision-free generation.
   - `test/services/device_identity_repository_test.dart`: 4 unit tests covering fresh UUID generation, persistence, initial values, and clear.
   - `test/services/device_registration_service_test.dart`: 2 unit tests for success and failure handling.
   - `test/controllers/device_controller_test.dart`: 4 unit tests for initialization, successful registration, failed registration, and clearing messages.
   - `test/screens/settings_device_identity_test.dart`: 3 widget tests for unregistered rendering, registration tap flow, and error banner display.
   - Total mobile test suite: 96 tests passing (`flutter test` -> PASS).
7. **Static Analysis & Build Verification:**
   - `dart analyze lib test`: `No issues found!` (0 errors, 0 warnings, 0 lints).
   - `flutter build apk --debug`: Compiled `build\app\outputs\flutter-apk\app-debug.apk` in 90.1s (Application ID: `com.talkbridge.prototype`).

### Next Planned Task:
- **Task 3.5: Firebase Project & FCM Token Registration (Hour 17)**

---

## Task 3.4B (Checkpoint A): Device Registration Hardening and Secure Credential Storage

- **Date:** 2026-11-23
- **Status:** PASS (Bearer token authentication & cross-device 403 authorization on GET /v1/devices/{id}, re-registration ownership check, FlutterSecureStorage with in-memory test fallback, legacy token migration, 11 backend device tests passing, 99 mobile tests passing)
- **Phase:** Phase 2 - App/Backend Foundation (Hours 7-18)
- **Commit:** `f143a91` (`fix(security): harden device registration and credential storage`)

### Changes Made:
1. **Backend Security Infrastructure (`services/backend/app/core/security.py`):**
   - Implemented HMAC-SHA256 device credential token generator and validator (`create_device_token`, `verify_device_token`).
   - Token format: `tb_dev.<payload_base64>.<sig_base64>` containing `device_id`, `installation_id`, and `iat`.
   - Implemented `get_current_device` dependency extracting and verifying Bearer authentication, enforcing 401 (`WWW-Authenticate: Bearer`) on missing/invalid tokens.
2. **Backend API Protection (`services/backend/app/api/routes/devices.py`):**
   - Protected `GET /v1/devices/{device_id}`: Requires valid device Bearer token. Checks device ownership and rejects mismatched callers with `403 Forbidden` (`Cannot access another device profile`).
   - Protected `POST /v1/devices/register`: If `installation_id` already exists, requires valid Bearer token proving ownership of that installation before returning existing device credentials; unauthorized callers receive `403 Forbidden`.
   - Offline mock registration strictly guarded to `development` mode (`settings.environment == "development"`).
3. **Mobile Secure Storage & Legacy Migration (`apps/mobile/lib/services/`):**
   - Created `SecureCredentialStore` abstraction with `FlutterSecureCredentialStore` (`flutter_secure_storage`) and `FakeSecureCredentialStore`.
   - Updated `LocalDeviceIdentityRepository`: Segregated `deviceToken` from plaintext `SharedPreferencesAsync` into secure storage.
   - Added automatic migration: reads legacy plaintext token if present, saves to secure storage, and scrubs plaintext copy immediately.
   - Guarded headless widget tests with a 100ms platform timeout fallback to prevent `tester.pumpAndSettle()` deadlocks.
   - Updated `HttpDeviceRegistrationService` to forward existing `Authorization: Bearer <deviceToken>` during re-registration.
4. **Verification & Tests:**
   - 11 backend device unit tests passing (`uv run pytest tests/test_devices.py`).
   - 99 mobile unit and widget tests passing (`flutter test`).
   - Static analysis: `dart analyze` (0 issues), `ruff check .` (0 issues).

---

## Task 3.5 (Checkpoint B): Authenticated Firebase Cloud Messaging Foundation (Hours 17–18)

- **Date:** 2026-11-23
- **Status:** PASS (Graceful unconfigured Firebase handling, push token hashing with SHA-256 and Fernet encryption, POST /v1/devices/{id}/push-token with Bearer ownership validation, typed IncomingCallPayload, 15 backend device/token tests passing, 105 mobile tests passing)
- **Phase:** Phase 2 - App/Backend Foundation (Hours 17-18)
- **Commit:** `f9a7215` (`feat(notifications): establish authenticated Firebase messaging foundation`)

### Changes Made:
1. **Backend Token Cryptography & Storage (`services/backend/app/`):**
   - Added `cryptography` package to backend dependencies.
   - Implemented Fernet symmetric token encryption in `app/core/security.py` (`encrypt_push_token`, `decrypt_push_token`) deriving key material from device secret.
   - Added `PushTokenRegisterRequest` and `PushTokenResponse` Pydantic schemas in `app/schemas/device.py` (ensuring raw tokens are never echoed back).
   - Implemented `POST /v1/devices/{device_id}/push-token` in `app/api/routes/devices.py`:
     - Requires Bearer authentication and verifies caller matches `device_id` (403 on mismatch).
     - Computes SHA-256 hash for fast database lookup and deduplication.
     - Stores encrypted payload with AES-CBC/Fernet.
     - Upserts into `device_push_tokens` (updating `fcm_token_hash`, `encrypted_token`, `platform`, `updated_at`).
2. **Mobile Firebase Messaging Configuration (`apps/mobile/`):**
   - Added `firebase_core: ^3.13.0` and `firebase_messaging: ^15.2.5` to `pubspec.yaml`.
   - Configured `android/settings.gradle.kts` and `android/app/build.gradle.kts` with conditional plugin resolution:
     - Applies `com.google.gms.google-services` ONLY if `google-services.json` is physically present.
     - Gracefully prevents Gradle build failures when Firebase credentials are not yet provisioned.
3. **Mobile Push Architecture & Payload Modeling (`apps/mobile/lib/`):**
   - Created typed `IncomingCallPayload` model (`lib/models/incoming_call_payload.dart`):
     - Parses `session_id`, `caller_e164`, `caller_name`, `source_language`, `target_language`, and `app_room_name`.
     - Validates payload structure and ensures zero simulated/fake calls on malformed data.
   - Created `NotificationService` contract (`lib/services/notification_service.dart`):
     - `FirebaseNotificationService`: Initializes safely; if `Firebase.initializeApp()` throws or file is absent, flags `isConfigured: false` without crashing.
     - `FakeNotificationService`: Deterministic test fake supporting programmatic incoming push simulation.
   - Updated `DeviceRegistrationService` with `registerPushToken` API method.
4. **Verification & Tests:**
   - 15 backend device tests passing (44 total non-integration backend tests).
   - 105 mobile tests passing (`flutter test`).
   - Clean lint and static analysis across backend and mobile.

---

## Task 3.6 (Checkpoints C & D): LiveKit Media Room Isolation & Client Connection Foundation (Hours 19–20)

- **Date:** 2026-11-23
- **Status:** PASS (Strict two-room isolation enforced tb-call-{session_id}-app vs tb-call-{session_id}-pstn, least-privilege LiveKit token generation, POST /v1/calls/token endpoint with session authorization, LiveKitConnectionService mobile abstraction with livekit_client, 53 non-integration backend tests passing, 111 mobile tests passing)
- **Phase:** Phase 3 - LiveKit Android Media (Hours 19-24)
- **Commit:** `c6ff5a9` (`feat(realtime): establish LiveKit room and client foundations`)

### Changes Made:
1. **Backend Two-Room Isolation & Token Generation (`services/backend/app/`):**
   - Added `livekit-api` dependency to backend.
   - Created `LiveKitService` (`app/services/livekit_service.py`):
     - Enforces strict canonical room naming: `tb-call-{session_id}-app` and `tb-call-{session_id}-pstn`.
     - Generates least-privilege LiveKit `AccessToken` with `VideoGrants`:
       - `room_join: True`, `room: tb-call-{session_id}-app`.
       - `can_publish: True`, `can_subscribe: True`.
       - `room_admin: False`, `room_create: False`, `can_publish_data: True`.
       - Expiration: strictly limited to 15 minutes (900s).
       - Explicitly rejects any request attempting to target `-pstn` rooms.
2. **Backend Call Token Route (`services/backend/app/api/routes/calls.py`):**
   - Implemented route `POST /v1/calls/token` (and `/api/v1/calls/token`):
     - Requires Bearer device authentication.
     - Validates `CallTokenRequest` (`session_id`).
     - Verifies session exists and device is participant (or in-memory mock during development).
     - Returns `CallTokenResponse` (`token`, `ws_url`, `room_name`, `expires_in`).
   - Registered `calls.router` in `app/api/router.py`.
3. **Mobile LiveKit Client Foundation (`apps/mobile/`):**
   - Added `livekit_client: ^2.14.0` to `pubspec.yaml`.
   - Created `LiveKitConnectionService` contract (`lib/services/livekit_service.dart`):
     - Streams: `connectionStateStream` (`LiveKitConnectionStatus`), `remoteTracksStream` (`LiveKitTrackInfo`).
     - Methods: `connect(wsUrl, token)`, `disconnect()`, `setMicrophoneEnabled(bool)`.
     - `DefaultLiveKitConnectionService`: Implemented on top of `livekit_client.Room` with lifecycle listeners for `RoomDisconnectedEvent`, `TrackSubscribedEvent`, `TrackUnsubscribedEvent`.
     - `FakeLiveKitConnectionService`: Deterministic test fake supporting state transitions and track simulation without native WebRTC drivers.
4. **Verification & Tests:**
   - 5 backend call and LiveKit token unit tests added (`tests/test_calls.py`).
   - Total backend tests: 53 passing non-integration tests (6 live PostgreSQL integration tests deselected).
   - 6 mobile LiveKit tests added (`test/services/livekit_service_test.dart`).
   - Total mobile tests: 111 passing unit and widget tests (`flutter test`).
   - Static analysis: `dart analyze lib test` (0 issues), `ruff check .` (0 issues).

---


## Task 3.7 (Checkpoint A & B): Security Hardening, Token Strictness & LiveKit Audio Transport (Hours 21–22)

- **Date:** 2026-11-25
- **Status:** PASS (google-services.json ignored and verified, strict backend token authorization 401/403/404/410, plain-text memory fallbacks removed, push payload sensitive data scrubbed, LiveKitConnectionService audio publication, mic mute/unmute, speakerphone routing via AudioManager, 10 LiveKit tests passing, 55 backend unit tests passing)
- **Phase:** Phase 3 - LiveKit Android Media (Hours 21-22)
- **Commits:**
  - `1c38d9e` (`fix(security): protect credentials and minimise signalling metadata`)
  - `563ccc8` (`feat(audio): implement LiveKit microphone and playback controls`)

### Changes Made:
1. **Security & Signalling Hardening:**
   - Added `google-services.json` to `.gitignore` to prevent credential leakage. Verified match with Firebase package `com.talkbridge.prototype`.
   - Hardened `services/backend/app/api/routes/calls.py`: Replaced dev mock fallback with strict database session lookup (404), device ownership enforcement (403), and terminated call rejection (410 Gone).
   - Removed insecure plain-text memory fallback stores in mobile `SecureCredentialStore` and `DeviceIdentityRepository`.
   - Added strict payload validator in `IncomingCallPayload` rejecting sensitive speech text, transcripts, and credentials over push channels.
2. **Mobile LiveKit Audio Publishing & Routing:**
   - Extended `LiveKitConnectionService` with `publishMicrophone(permissionService)`, `setMicrophoneEnabled(bool)`, `setSpeakerphoneEnabled(bool)`, and reactive state streams (`microphoneStateStream`, `speakerphoneStateStream`).
   - Implemented `AudioManager.instance.setSpeakerOutputPreferred` for dynamic speakerphone/earpiece routing.
   - Enforced strict two-room decoupling: any client attempt to target a `-pstn` room throws `ArgumentError`.
   - Contextual microphone permissions requested via `PermissionService` before track publication.
3. **Verification & Tests:**
   - 10 unit tests passing in `apps/mobile/test/services/livekit_service_test.dart`.
   - 7 call route unit tests passing in `services/backend/tests/test_calls.py`.

---

## Task 3.8 (Checkpoint C): Real Call-State Integration & LiveKit Event Orchestration (Hours 23–24)

- **Date:** 2026-11-25
- **Status:** PASS (Independent progress flags in CallSession, decoupled WebRTC connected from PSTN answered, interactive mic mute and speakerphone controls in ActiveCallScreen, complete disconnect cleanup, late-event rejection, 123 mobile tests passing, flutter analyze 0 issues, debug APK compiled successfully)
- **Phase:** Phase 3 - LiveKit Android Media (Hours 23-24)
- **Commit:** `842cde7` (`feat(calling): integrate LiveKit events with call state management`)

### Changes Made:
1. **Call Session Progress Flags (`apps/mobile/lib/models/call_session.dart`):**
   - Added independent transport progress flags: `isDeviceAuthenticated`, `isRoomTokenIssued`, `isWebRtcConnected`, `isPstnRinging`, `isPstnAnswered`, `isWorkerReady`, `isSpeakerphoneOn`, `isMicrophoneMuted`.
2. **CallController State Machine Integration (`apps/mobile/lib/controllers/call_controller.dart`):**
   - Integrated `LiveKitConnectionService` lifecycle listeners directly into `CallController`.
   - Architectural invariant: `onWebRtcConnected()` sets `isWebRtcConnected = true` but keeps call status as `connecting`. The duration timer and `connectedPassthrough` state begin only upon authoritative `onPstnAnswered()`.
   - Added `toggleMicrophone()` and `toggleSpeakerphone()` delegating directly to `LiveKitConnectionService`.
   - Implemented clean teardown on disconnect and strict rejection of late transport events on terminated sessions.
3. **ActiveCallScreen Audio Controls (`apps/mobile/lib/screens/call/active_call_screen.dart`):**
   - Upgraded secondary audio controls to interactive `_AudioButton` bound to controller toggles with fallback disclosure when service is absent.
4. **Verification & Build:**
   - Full Flutter test suite: 123 automated tests passing (`flutter test`).
   - Static analysis: `flutter analyze` reports `No issues found!` (0 errors, 0 warnings, 0 lints).
   - LiveKit Cloud token generation verified against configured credentials.
   - Android debug APK compiled successfully: `apps/mobile/build/app/outputs/flutter-apk/app-debug.apk` (228 MB, 102.1s).

---


## Task 4.1 (Sprint 4 Checkpoints 1–4): Exotel SIP Gateway, PSTN Call Control Plane, Verified Webhooks & Two-Room Passthrough Bridge (Hours 25–30)

- **Date:** 2026-11-25
- **Status:** PARTIAL (Offline Checkpoints 1–4, LiveKit Cloud SIP inspection, PostgreSQL integration tests, backend/worker/Flutter suites ALL PASS; Live PSTN dialing & Exotel Dynamic SIP Trunking BLOCKED BY PROVIDER — Exotel account is `Trial` without Dynamic SIP v2 entitlement; Physical Android audio testing PENDING device attachment)
- **Phase:** Phase 4 & 5 Foundations - Exotel/LiveKit PSTN & Isolated Bridge (Hours 25–30)
- **Commits:**
  - `423d98d` (`feat(telephony): add Exotel SIP gateway configuration`)
  - `9e0e0ca` (`feat(calling): implement authenticated PSTN call sessions`)
  - `83aa83b` (`feat(webhooks): implement verified telephony lifecycle events`)
  - `d589849` (`feat(worker): add isolated two-room passthrough audio bridge`)

### Provider Readiness Findings (Read-Only Probe):
1. **LiveKit Cloud Telephony:** API active and accessible (`RoomService` & `SIPService` operational; 0 inbound trunks, 0 outbound trunks, 0 dispatch rules currently provisioned; `LIVEKIT_SIP_INBOUND_TRUNK_ID` and `LIVEKIT_SIP_OUTBOUND_TRUNK_ID` unset).
2. **Exotel Account:** Active on `api.exotel.com` cluster (`Type: Trial`), 1 voice-capable Exophone detected (`+91804...`), `EXOTEL_DID_E164` / `EXOTEL_SIP_*` unset in `.env`. Probing `GET /v2/accounts/{sid}/trunks` returns HTTP `400` (`Exotel API Version v2 not supported. Contact Exotel for details.`). No invented trunk IDs or billable test calls were executed.

### Changes Made:
1. **Checkpoint 1 — Exotel & LiveKit SIP Gateways (`services/backend/app/services/`):**
   - Created `exotel_service.py`: `ExotelSipConfig` strict Pydantic validation, `ExotelErrorCategory`, `HttpExotelGateway` (bounded connect/read timeouts, HTTPS Basic auth, missing-entitlement detection on 400/403), `FakeExotelGateway`, and sanitized diagnostics.
   - Extended `livekit_service.py`: `LiveKitSipGateway` interface (`LiveKitCloudSipGateway` + `FakeLiveKitSipGateway`) enforcing that `create_outbound_sip_participant` targets `-pstn` rooms only and mobile client tokens target `-app` rooms only.
   - Added SIP, webhook, allowlist (`DEMO_ALLOWED_DESTINATIONS`), timeout, and rate-limit fields to `Settings` (`app/core/config.py`) and `.env.example`, redacting secrets in `safe_summary()`.
   - Promoted `httpx>=0.27.0` to runtime dependencies in `pyproject.toml`.
2. **Checkpoint 2 — Real Call Session Control Plane (`services/backend/app/services/call_session_service.py`, `app/api/routes/calls.py`, `app/schemas/call.py`):**
   - Implemented `POST /v1/calls/outgoing` with E.164 validation, `DEMO_ALLOWED_DESTINATIONS` allowlist enforcement, per-device rate limiting, single-active-call invariant, and `Idempotency-Key` replay prevention so client retries never trigger duplicate billable SIP attempts.
   - Implemented `GET /v1/calls/{call_id}`, `POST /v1/calls/{call_id}/accept`, `POST /v1/calls/{call_id}/decline`, `POST /v1/calls/{call_id}/mode` (requires active call + consent notice confirmation), and idempotent `POST /v1/calls/{call_id}/end` (tearing down SIP participant and both LiveKit rooms).
   - Fixed Security Audit terminal status bug in `/v1/calls/token`: replaced invalid `("ended", "failed", "cancelled", "completed")` check with PostgreSQL-constrained `TERMINAL_CALL_STATUSES` (`ended`, `failed`, `expired`).
   - Verified calls never transition to `active` merely upon `CreateSIPParticipant` return; session stays `connecting` until authoritative signalling confirms PSTN answer.
3. **Checkpoint 3 — Verified Telephony Webhooks (`services/backend/app/services/webhook_service.py`, `app/api/routes/webhooks.py`, `app/schemas/webhook.py`):**
   - Implemented `POST /v1/webhooks/livekit` using `livekit.api.TokenVerifier` + `WebhookReceiver` (JWT signature + SHA-256 raw body verification), 5-minute timestamp replay protection, `webhook_events` deduplication, `sip.callStatus` (`dialing`/`ringing`/`active`/`hangup`) lifecycle updates, and terminal-state protection.
   - Implemented `POST /v1/webhooks/exotel` using documented shared-token auth (`EXOTEL_WEBHOOK_TOKEN` via Bearer/Basic/Header/Query constant-time check), HTTPS enforcement outside development, fail-closed `503` when unconfigured, Exotel-to-DB status mapping (`completed -> ended`, `busy/no-answer/failed -> failed`), and sanitized `payload_hash` auditing (no audio/transcripts/credentials persisted).
4. **Checkpoint 4 — Isolated Two-Room Passthrough Audio Bridge (`services/worker/`):**
   - Created `services/worker/pyproject.toml` (`livekit==1.3.0`, `livekit-api==2.0.1`, `numpy`, `pytest`, `ruff`) and `uv.lock`.
   - Implemented `app/config.py`, `app/audio_utils.py` (in-memory stereo-to-mono downmix, linear resampling, 20ms PCM chunking), `app/bridge.py` (`TwoRoomPassthroughBridge`, `LiveKitRoomEndpoint`, `FakeRoomEndpoint`), and `app/main.py`.
   - Enforced separate worker connections & scoped tokens for `tb-call-{id}-app` and `tb-call-{id}-pstn`, authorized track filtering, self-echo prevention, fail-closed muting when `TRANSLATED` mode is selected without Sarvam translator availability, bounded queues, zero disk/transcript persistence, and clean hang-up teardown.

### Verification & Test Results:
- **Backend:** `ruff check .` (0 issues), `ruff format --check .` (48 files clean), `pytest -m "not integration"` (**74/74 passed** in 124.42s), `pytest -m integration` (**6/6 live PostgreSQL tests passed** in 12.42s).
- **Worker:** `ruff check .` (0 issues), `ruff format --check .` (7 files clean), `pytest -v` (**10/10 passed** in 1.25s).
- **Mobile:** `flutter analyze` (`No issues found!` in 21.3s), `flutter test --no-pub` (**123/123 passed** in 14s); existing debug APK (`228,197,026` bytes) preserved since no mobile files changed.
- **Physical Android & Real PSTN Call:** `flutter devices` shows no attached Android device (`PENDING`); real PSTN calls `BLOCKED BY PROVIDER` pending Exotel Dynamic SIP v2 enablement & KYC/trunk provisioning.

---


## Task 5.1 (Sprint 5 Checkpoints 1–7): Real-Time Sarvam Interpretation Engine + LiveKit Worker Integration (Hours 37–66 Core AI Pipeline)

- **Date:** 2026-11-26
- **Status:** PARTIAL / PASS FOR AI & CLOUD MEDIA (LiveKit two-room passthrough & `TRANSLATED` Cloud smoke test PASS; Saaras v4 STT + Mayura v1 + Bulbul v4 Flash live API verification using synthetic voice samples PASS; Human mic/PSTN phone conversation remains PENDING Exotel SIP entitlement & physical Android device)
- **Phase:** Phase 5 & Phase 6 - Isolated Worker & Real-Time AI Pipeline
- **Commits:**
  - `e33427c` (`fix(worker): validate LiveKit media bridging and room isolation`)
  - `e776276` (`feat(ai): implement Saaras realtime speech recognition`)
  - `233142e` (`feat(ai): add bidirectional Tamil Telugu translation`)
  - `81ed223` (`feat(ai): implement Bulbul streaming voice synthesis`)
  - `f0403dd` (`feat(worker): integrate complete bidirectional Sarvam interpretation worker`)

### Changes Made:
1. **Checkpoint 1 — LiveKit Worker Integration Validation (`services/worker/app/bridge.py`):**
   - Verified `LiveKitRoomEndpoint` against two real LiveKit Cloud rooms (`tb-call-{id}-app` & `tb-call-{id}-pstn`) with synthetic 48 kHz tones (`app->pstn: 42`, `pstn->app: 39`, `rejected: 0`, `pstn_from_worker_only: True`).
   - Hardened task-set tracking (`_stream_tasks: set`) and `AudioSource.aclose()` cleanup on disconnect.
2. **Checkpoint 2 — Saaras v4 Real-Time STT (`services/worker/app/saaras_stt.py`):**
   - Implemented `SarvamSaarasSttClient` (`wss://api.sarvam.ai/speech-to-text-realtime/ws`, `model=saaras:v4`, `encoding=linear16`, `sample_rate=16000`, `turn_detection=vad`).
   - Implemented 48 kHz→16 kHz PCM conversion, `session.begin` handshake gating, `transcript.partial` vs `transcript.final` separation, utterance deduplication, keepalive pings, bounded retries, and `FakeSaarasSttClient`.
3. **Checkpoint 3 — Mayura v1 Bidirectional Translation (`services/worker/app/mayura_translate.py`):**
   - Implemented `SarvamMayuraTranslationClient` (`https://api.sarvam.ai/translate`, `model=mayura:v1`, `mode=modern-colloquial`) for direct `ta-IN -> te-IN` and `te-IN -> ta-IN` pairs.
   - Enforced pair validation (no same-language or English pivot fallback), length bounds (`1000` chars), utterance ID deduplication, per-direction ordering locks, 429/5xx retries, and `FakeTranslationClient`.
4. **Checkpoint 4 — Bulbul v4 Flash Streaming TTS (`services/worker/app/bulbul_tts.py`):**
   - Implemented `SarvamBulbulTtsClient` (`wss://api.sarvam.ai/text-to-speech/ws?model=bulbul:v4-flash&send_completion_event=true`, `output_audio_codec=linear16`, `speech_sample_rate=22050`, resampled to 48 kHz 20 ms `PcmFrame`s).
   - Validated live Tamil/Telugu speaker personas (`gokul_ta_narration`, `kavitha_te_conversation`), handled `event.event_type == "final"` server completion, even-byte int16 sample alignment, cancellation, and `FakeBulbulTtsClient`.
5. **Checkpoints 5 & 6 — Bidirectional Interpreter Worker & Privacy-Preserving Metrics (`services/worker/app/interpreter_worker.py`, `metrics.py`, `main.py`, Backend `call_session_service.py`):**
   - Built `BidirectionalInterpreterWorker` executing concurrent Direction A & Direction B pipelines with explicit `WorkerState`, per-direction sequential utterance loops, mode generation cancellation, fail-closed `TRANSLATED` enforcement (zero raw voice leakage), ephemeral caption emission, and `PipelineMetricsTracker` (p50/p90 latency without transcript/audio logging).
   - Updated backend `CallModeUpdateRequest` / `change_call_mode` to enforce `worker_ready=True` (HTTP `503` fail-closed when worker unready).

### Verification & Measured Live Results:
- **Worker:** `ruff check .` (0 issues), `ruff format --check .` (16 files clean), `pytest -v` (**25/25 passed** in 2.53s).
- **Backend:** `ruff check .` (0 issues), `ruff format --check .` (48 files clean), `pytest -m "not integration"` (**74/74 passed** in 126.15s), `pytest -m integration` (**6/6 passed** in 12.44s).
- **Live Sarvam Pipeline Smoke (`scripts/test_sprint5_live_sarvam.py`, synthetic voice input):**
  - `ta-IN -> te-IN`: STT final `64.6 ms` | Mayura `1584.6 ms` | Bulbul TTFC `576.3 ms` (`94` output frames).
  - `te-IN -> ta-IN`: STT final `47.9 ms` | Mayura `1292.2 ms` | Bulbul TTS TTFC `564.9 ms` (`54` output frames).
- **Live LiveKit Cloud Two-Room `TRANSLATED` Smoke:** `worker_state=ready_translated`, `pstn_frames_received=5`, `forwarded_passthrough_frames=0`, `stt_final_p50=58.17 ms`, `translation_p50=1399.58 ms`, `tts_ttfc_p50=583.73 ms`, `playback_start_p50=1983.68 ms`, **`end_to_end_p50=2041.85 ms`**.
- **Mobile:** `flutter test --no-pub` (**123/123 passed** in 23s); no mobile source files modified.

---


## Task 6.1 (Sprint 6 Checkpoints 0–10): Dual Calling Modes (`internet` & `regular_number`) + Mobile Call Control + Notification Signalling

- **Date:** 2026-11-26
- **Status:** PARTIAL / PASS FOR SOFTWARE & CLOUD MEDIA (Mode A Internet Call backend/worker/mobile lifecycle, Alembic `003_dual_call_invitations` live migration, `0` FFI cleanup warning on LiveKit Cloud `-app <-> -peer` smoke, dual AI consent gates, incoming notification signalling & APK build PASS; Two-Phone Physical Android hardware test & Exotel SIP PSTN dialing PENDING / PROVIDER_BLOCKED)
- **Phase:** Phase 7–8 Core Dual-Mode Architecture & Real Call Control
- **Commits:**
  - `887bb14` (`docs(audit): add implementation coverage matrix against 120h roadmap`)
  - `61ff2d5` (`feat(calling): add secure internet call invitations`)
  - `57fccf4` (`feat(backend): implement internet calling lifecycle`)
  - `d06de9f` (`feat(worker): support internet and PSTN call transports`)
  - `4ec2c5b` (`feat(mobile): integrate dual calling modes`)
  - `bd13289` (`feat(notifications): connect incoming internet call signalling`)

### Changes Made:
1. **Checkpoint 0 — Coverage Audit (`IMPLEMENTATION_COVERAGE.md`):**
   - Audited Hours 1–120 against `TalkBridge_Vibe_Coding_Docs/docs/06_IMPLEMENTATION_PLAN.md` and `HOUR_BY_HOUR_120H.md`, distinguishing `IMPLEMENTED`, `UNIT_TESTED`, `INTEGRATION_VERIFIED`, `PROVIDER_BLOCKED`, and `NOT_IMPLEMENTED`.
2. **Checkpoint 1 & 2 — Dual Call Transport Schema & Secure Discovery (`alembic/versions/003_dual_call_mode_and_invitations.py`, `app/models/`, `app/api/routes/devices.py`, `app/services/livekit_service.py`):**
   - Added `call_type` (`internet` | `regular_number`), `peer_device_id`, `peer_room_name` (`tb-call-{id}-peer`), `caller_webrtc_connected_at`, `peer_webrtc_connected_at`, `peer_consent_confirmed_at`, and `worker_status` to `call_sessions`, plus made `callee_e164` and `pstn_room_name` nullable for non-PSTN Internet Calls.
   - Added non-guessable, rotatable `invite_code` (`TB-XXXX-XXXX`) to `app_devices` + `POST /v1/devices/{id}/invite-code/rotate` (strict device ownership `403`, zero public user directory).
   - Created `call_invitations` table with no-self-call, language-pair, status, and idempotency constraints plus PostgreSQL RLS enabled; applied migration `003_dual_call_invitations` live to Supabase PG 17.12.
   - Implemented `generate_peer_room_token` strictly scoped to `-peer` room, isolated from `-app` and `-pstn`.
3. **Checkpoint 3 & 6 Backend — Internet Calling Lifecycle & Worker Coordinator (`app/services/internet_call_service.py`, `worker_manager.py`, `push_dispatcher.py`, `app/api/routes/internet_calls.py`):**
   - Implemented `POST /v1/internet-calls/invitations`, `GET /invitations/pending` (with auto-expiry), atomic one-time `POST /invitations/{id}/accept` (returns `-peer` token, transitions to `connecting` without fabricating `active`), `decline`, `cancel`, dual WebRTC connection confirmation (`POST /{id}/connected` activating call only after both connected), dual consent (`POST /{id}/consent`), `POST /{id}/mode` (fail-closed `400`/`503`), secret-protected worker callback (`POST /{id}/worker-status`), role-scoped tokens (`POST /{id}/token`), and teardown (`POST /{id}/end`).
4. **Checkpoint 5 — Worker Dual-Transport & LiveKit FFI Cleanup Fix (`services/worker/app/`):**
   - Extended `validate_isolated_room_pair`, `mint_worker_room_token`, `BidirectionalInterpreterWorker`, and `main.py` (`--call-type internet|regular_number`) to support `-app <-> -peer` (`STANDARD`) alongside `-app <-> -pstn` (`SIP`), plus `announce_pstn_consent_notice()`.
   - Fixed `LiveKitRoomEndpoint.disconnect()` to unpublish local track and call `await self._room.disconnect()` before `await self._audio_source.aclose()`, eliminating `Attempted to drop unknown FFI handle` warnings cleanly.
5. **Checkpoint 4 & 7 — Mobile Dual-Mode Experience & Signalling (`apps/mobile/`):**
   - Updated `DeviceIdentity`, `DeviceRegistrationService`, `DeviceController`, and `SettingsScreen` to persist, copy, and rotate shareable `TB-XXXX-XXXX` invite codes.
   - Implemented `HttpCallService`, extended `CallController` / `CallSession` / `CallState` (`CallType.regularNumber` & `CallType.internet`), added explicit `AI Translation Consent` confirmation dialog in `ActiveCallScreen`, added Dual Mode Selector (`Regular Number` / `Internet Call`) + Incoming Invitation Banner in `CallHomeScreen`, and connected `CallSignallingController` (FCM + foreground polling) in `TalkBridgeApp`.

### Verification Summary:
- **Flutter Mobile:** `flutter pub get`, `flutter analyze --no-pub` (`No issues found!` in 53.0s), `flutter test --no-pub` (**127/127 passed**), `flutter build apk --debug` (`app-debug.apk`, `232,272,290` bytes in 91.0s), `flutter devices` (`0` physical Android phones attached).
- **Worker:** `ruff check .` (0 issues), `ruff format --check .` (17 files clean), `pytest -v` (**29/29 passed** in 5.07s); LiveKit Cloud `-app <-> -peer` passthrough smoke (`forwarded_passthrough=8`, `peer_rx_frames=5`, `rooms_isolated=True`, `0` unknown FFI handle warnings).
- **Backend:** Verified live migration `003_dual_call_invitations` on Supabase PG 17.12, `uv sync --frozen` (`54` packages), `ruff check .` (0 issues), `ruff format --check .` (56 files clean), `pytest -m "not integration"` (**81/81 passed** in 139.85s), and `pytest -m integration` (**6/6 live PostgreSQL tests passed** in 12.96s) — **87/87 total backend tests passing**.

---


---

## Sprint 7 — Production-Path Integration, AI Worker Control & Live Cloud Verification

- **Date:** 2026-11-26
- **Status:** COMPLETE FOR SOFTWARE & CLOUD INTEGRATION (Per-call worker subprocess supervision, synchronous `WorkerControlServer` mode sync, `WORKER_AUTH_SECRET` isolation, LiveKit participant state reconciliation, live `-app <-> -peer` Sarvam bidirectional speech + `tb.captions` data channel E2E verification, `--dart-define` mobile config, and `FcmHttpV1PushDispatcher` ALL PASS; Physical Two-Phone Hardware PENDING; Live FCM server push `CONFIGURATION_BLOCKED`; Exotel PSTN `PROVIDER_BLOCKED`)
- **Commits:**
  - `d6c0ffe` (`fix(worker): implement real per-call startup and supervision`)
  - `d39ff63` (`fix(media): synchronize authoritative worker translation modes`)
  - `41aaed1` (`fix(security): harden worker authority and AI consent gates`)
  - `a4f7b2f` (`feat(signalling): reconcile authoritative LiveKit participant state`)
  - `71eaad5` (`feat(media): verify complete dual-transport interpretation`)
  - `5659cbf` (`feat(captions): connect live worker data channel to Flutter`)
  - `744ad97` (`fix(mobile): complete backend LiveKit call lifecycle`)
  - `79255d1` (`feat(notifications): implement actual FCM dispatch`)
  - `db8f9b8` (`test(integration): verify full Internet Call cloud workflow`)

### Changes Made:
1. **Per-Call Subprocess Supervision & Lifespan Cleanup (`services/backend/app/services/worker_manager.py`, `app/main.py`):**
   - Implemented `InProcessWorkerCoordinator(spawn_subprocess=True)` with per-call `asyncio.Lock` deduplication, bounded readiness wait (`WORKER_STARTUP_TIMEOUT_SECONDS`), crash exit detection (`.poll()`), orphan termination, and FastAPI `lifespan` shutdown via `stop_all()`.
2. **Authoritative Worker Control Sync (`services/worker/app/main.py`, `interpreter_worker.py`):**
   - Built loopback `WorkerControlServer` (`127.0.0.1:0`) secured by per-session `tb_wrk.*` Bearer tokens, `request_id` replay protection, monotonic `seq` validation, and `_mode_lock` transition barriers (`BridgeMode.STOPPED` + queue flush before switching) ensuring fail-closed mode guarantees.
3. **Security Hardening & Authoritative LiveKit Reconciliation (`services/backend/app/core/security.py`, `call_session_service.py`, `livekit_service.py`, `webhook_service.py`):**
   - Separated `WORKER_AUTH_SECRET` from `DEVICE_AUTH_SECRET`; ignored deprecated client hints (`worker_ready`, `consent_notice_played`) in `change_call_mode`; added `POST /v1/calls/{call_id}/pstn-consent-confirm` for worker-authenticated remote PSTN consent.
   - Added `list_room_participants` on `LiveKitCloudSipGateway` / `FakeLiveKitSipGateway` to reject spoofed `/connected` self-reports (`409 Conflict`), reconcile `GET /v1/internet-calls/{call_id}`, and process signed LiveKit `-app`/`-peer` webhooks with worker cleanup on terminal transitions.
4. **Live Captions Data Channel (`services/worker/app/bridge.py`, `interpreter_worker.py`, `apps/mobile/lib/models/caption_event.dart`, `livekit_service.dart`, `call_controller.dart`, `active_call_screen.dart`):**
   - Added `publish_data` (`tb.captions`) in `LiveKitRoomEndpoint` and `BidirectionalInterpreterWorker` (partial & finalized turns, zero PostgreSQL/log persistence), plus `DataReceivedEvent` decoding and session-scoped partial->final caption rendering in `ActiveCallScreen`.
5. **Android Production Config & FCM HTTP v1 (`apps/mobile/lib/config/app_config.dart`, `services/backend/app/api/routes/devices.py`, `services/backend/app/services/push_dispatcher.py`):**
   - Added `AppConfig` (`--dart-define=TALKBRIDGE_API_BASE_URL`, HTTPS enforcement for remote hosts) wired into `HttpDeviceRegistrationService` and `HttpCallService`, plus explicit error handling in `CallController.onRoomTokenIssued`.
   - Fixed `/v1/devices/register` to encrypt `fcm_token` into `DevicePushToken.token_ciphertext` and implemented `FcmHttpV1PushDispatcher` (OAuth2 RS256 JWT exchange, 429/5xx retry, `UNREGISTERED` deactivation, honest `CONFIGURATION_BLOCKED` reporting when server credentials are unset).
6. **Live Cloud Verification (`services/worker/scripts/verify_dual_transport.py`, `services/backend/scripts/verify_internet_call_e2e.py`):**
   - Fixed `LiveKitRoomEndpoint.connect()` initial-track subscription & normalized `PARTICIPANT_KIND_` prefixes.
   - Executed live 20-step E2E Internet Call verification (`uvicorn` + Supabase PG + spawned worker + LiveKit Cloud + Sarvam AI): `passthrough_peer_active_rx=1`, `translated_peer_active_rx=100`, `translated_caller_active_rx=103`, `ta_to_te_total_turn_ms=5405.6`, `te_to_ta_total_turn_ms=5459.6`, `caller_data_channel_captions=31`, `peer_data_channel_captions=31`, `post_end_status=ended`, `post_end_worker=stopped`, `E2E_RESULT=PASS`.

### Verification Summary:
- **Worker:** `ruff check .` & `ruff format --check .` clean; `pytest -q` (**30 passed**).
- **Backend:** `ruff check .` & `ruff format --check .` clean; `pytest -m "not integration"` (**89 passed**), `pytest -m integration` (**6 passed**) — **95 total passed**.
- **Flutter:** `flutter analyze --no-pub` (`No issues found`), `flutter test --no-pub` (**132 passed**).


## 2026-11-26 — Sprint 8 (Phase 9): Local Transcript Persistence, Location Share & Network Resilience
- **Status:** COMPLETE (Unit/Widget Tested across Mobile, Worker, and Backend; Physical Device Testing Pending)
- **Changes Made:**
  1. **Local SQLite Transcript Persistence (`apps/mobile/lib/db/transcript_database.dart`, `call_controller.dart`, `history_screen.dart`, `talkbridge_app.dart`):**
     - Added `sqflite`, `path`, and `url_launcher` to `pubspec.yaml`.
     - Created `TranscriptRepository` (`SqfliteTranscriptRepository` + `InMemoryTranscriptRepository`) storing call summaries and finalized utterances strictly on-device.
     - Wired `CallController` to persist only finalized (`isFinal == true`) captions and call summaries; updated `HistoryScreen` with expandable call transcripts, refresh, swipe-to-delete, and clear-all GDPR deletion.
  2. **On-Demand Location Permission & Google Maps Share (`AndroidManifest.xml`, `permission_service.dart`, `active_call_screen.dart`):**
     - Added `ACCESS_COARSE_LOCATION` / `ACCESS_FINE_LOCATION` permissions, `checkLocationPermission()` / `requestLocationPermission()`, and an in-call **Location** action launching Google Maps.
  3. **Network Resilience Hardening (`services/worker/app/saaras_stt.py`, `apps/mobile/lib/controllers/call_controller.dart`, `active_call_screen.dart`):**
     - Upgraded `SarvamSaarasSttClient` WebSocket reconnect delay to capped exponential backoff (`min(8.0, base * 2^(attempt-1))`).
     - Added `CallController.isReconnecting` state and `Reconnecting audio...` banner in `ActiveCallScreen`.
- **Verification Summary:**
  - **Worker:** `ruff check .` & `ruff format --check .` clean; `pytest -q` (**30 passed**).
  - **Backend:** `ruff check .` & `ruff format --check .` clean; `pytest -m "not integration" -q` (**89 passed**).
  - **Flutter:** `flutter analyze --no-pub` (`No issues found!`); `flutter test --no-pub` (**136 passed**).


## 2026-11-26 — Sprint 8R: Missing PSTN Readiness Recovery + Phase 9 Corrections
- **Status:** COMPLETE (Offline/Unit/Widget/Docker-Compose Verified; Live PSTN & Physical Device Testing Pending External Provisioning/Hardware)
- **Changes Made:**
  1. **Sprint 8R Recovery Audit (`SPRINT_8R_RECOVERY_AUDIT.md`):**
     - Reconciled Roadmap Hours 1–120 against accelerated Sprints 5–8 and documented exact implementation, incomplete integration, provider-blocked, and Sprint 9 hardware items.
  2. **PSTN Provider Readiness Diagnostics (`services/backend/app/services/pstn_readiness_service.py`, `GET /v1/calls/pstn/readiness`):**
     - Implemented `evaluate_pstn_readiness()` reporting inbound/outbound readiness, missing requirements, Exotel trial blockers, and redacted secrets.
  3. **Outbound & Inbound PSTN Call Lifecycle (`call_session_service.py`, `webhook_service.py`, `calls.py`):**
     - Integrated `WorkerCoordinator.start_worker(call_type="regular_number")` in `initiate_outgoing_call()` and `accept_call_session()`, failing closed if worker startup fails.
     - Implemented authenticated inbound DID bootstrap (`_bootstrap_inbound_pstn_session`, `_resolve_active_device_for_did`, `GET /v1/calls/incoming/pending`) rejecting unknown/inactive/ambiguous DIDs and duplicate webhooks.
  4. **Worker-Authoritative Disclosure & Consent (`POST /v1/calls/{call_id}/pstn-disclosure`):**
     - Enforced worker-authenticated PSTN disclosure recording before `TRANSLATED` mode activation; caller spoofing returns `401`.
  5. **Mobile CallStyle, Transcript Privacy & Real GPS Location Share (`MainActivity.kt`, `AndroidManifest.xml`, `language_preferences.dart`, `preferences_controller.dart`, `talkbridge_app.dart`, `settings_screen.dart`, `active_call_screen.dart`):**
     - Added native Android `CallStyle` incoming-call notification and `MethodChannel('com.talkbridge/share')`.
     - Added `android:allowBackup="false"`, `saveLocalTranscripts` opt-in toggle in Settings, and `shouldPersistTranscripts` gate in `TalkBridgeApp`.
     - Replaced static `My Location` Maps query with real `geolocator` GPS coordinates (`lat,lng`), one-time share sheet, and clipboard copy without persistent location storage.
  6. **Container Security (`.dockerignore`, `Dockerfile`):**
     - Added `.dockerignore` excluding `.env`, keystores, DBs, and build artifacts; updated `Dockerfile` with non-root `talkbridge` user and `HEALTHCHECK`.
- **Verification Summary:**
  - **Backend:** `ruff check .` & `ruff format --check .` clean (`61 files already formatted`); `pytest -m "not integration" -q` (**95 passed**, 6 integration deselected).
  - **Worker:** `ruff check .` clean; `pytest -q` (**30 passed**).
  - **Flutter:** `flutter analyze --no-pub` (`No issues found!`); `flutter test --no-pub` (**136 passed**); `flutter build apk --debug --no-pub` succeeded (`app-debug.apk` `233,059,678` bytes).
  - **Docker:** `docker compose config` exited `0`.
