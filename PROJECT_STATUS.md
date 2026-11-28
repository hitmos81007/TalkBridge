# TalkBridge Project Status

**Current Date:** 2026-11-28  
**Current Phase:** MVP Milestone Closure — Mode A Internet Calling Verified on Physical Android Hardware  
**Overall Status:** GREEN / INTERNET CALLING MVP: USER-VERIFIED WORKING PROTOTYPE (`USER_VERIFIED_HARDWARE_PASS`) / MODE B REGULAR NUMBER PSTN `PROVIDER_BLOCKED` (Two-phone physical Android test confirmed bidirectional Tamil ↔ Telugu translation, live captions, and invite code discovery; Mode B software complete, awaiting Exotel Dynamic SIP v2 upgrade; 139 Flutter + 96 Backend + 31 Worker Automated Tests Passing; Release APK Built & SHA-256 Manifest Verified; Official Closure Report in `docs/release/TALKBRIDGE_MVP_CLOSURE_REPORT.md`)

---

## 1. Milestone Tracker

| Phase | Description | Hours | Status | Target Completion |
|---|---|---:|---|---|
| Phase 1 | Setup and Provider Gate | 1–6 | **COMPLETE** | Hour 6 |
| **Phase 2** | **App/Backend Foundation** | **7–18** | **COMPLETE** | **Hour 18** |
| **Phase 3** | **LiveKit Android Media** | **19–24** | **COMPLETE** | **Hour 24** |
| **Phase 4** | **Exotel/LiveKit PSTN** | **25–30** | **PARTIAL (Blocked by Exotel SIP entitlement; Code & Bridge Complete)** | **Hour 30** |
| **Phase 5** | **Call Control & Isolated Worker** | **31–42** | **COMPLETE (Core control plane, webhooks & two-room worker verified)** | **Hour 42** |
| **Phase 6** | **Real-Time AI Pipeline** | **43–66** | **COMPLETE (Saaras/Mayura/Bulbul bidirectional pipeline + LiveKit synthetic harness verified; human voice pending hardware)** | **Hour 66** |
| Phase 7 | Outgoing App Call (Mode B SIP + Mode A Internet) | 67–72 | **COMPLETE (Dual-mode UI, LiveKit Media & Session FSM verified; Exotel PSTN SIP BLOCKED)** | Hour 72 |
| Phase 8 | Incoming Signalling & Mid-Call Consent/Translation | 73–84 | **COMPLETE (Dual-mode incoming polling + CallStyle actions + 5-state consent verified)** | Hour 84 |
| Phase 9 | Supporting Features & Hardening | 85–96 | **COMPLETE (Local sqflite transcripts + GDPR delete, Location/Maps share, exponential STT backoff & WebRTC reconnect banner)** | Hour 96 |
| Phase 10 | Validation, Release & Demo | 97–120 | **INTERNET CALLING MVP CLOSED (`USER_VERIFIED_HARDWARE_PASS`); Mode B PSTN Telephony PROVIDER_BLOCKED** | Hour 120 |

---

## 2. Completed Milestones

- [x] **Hour 1:** Scope freeze signed off (v1: 1 Android user + 1 PSTN user, Tamil `ta-IN` ↔ Telugu `te-IN`, two-room media isolation, local transcript only).
- [x] **Task 1.1:** Workspace scaffolding complete (Git repository, monorepo directory layout, `.gitignore`, `.env.example`).
- [x] **Task 1.2:** Development environment finalized (Python 3.12 virtualenvs via `uv`, Flutter 3.50.1 Android project initialized, static analysis and widget test passing).
- [x] **Task 1.3 (Hour 4):** Sarvam AI Realtime API Smoke Tests Verified:
  - Direct `ta-IN` ↔ `te-IN` Translation via `mayura:v1` verified live in both directions (~1.45s avg latency, no English pivot).
  - Saaras v4 Realtime STT WebSocket protocol handshake and graceful lifecycle verified.
  - Bulbul v4 Flash Streaming TTS WebSocket verified with ~550ms time-to-first-chunk for both languages.
- [x] **Task 2.1 (Hour 7):** Flutter Android Build Verification:
  - Debug APK compiled successfully with NDK 28.2.13676358.
  - Application ID confirmed as `com.talkbridge.prototype`.
- [x] **Task 2.2 - Part A (Hour 8):** Android Permissions Infrastructure:
  - Configured core permissions in `AndroidManifest.xml` (`INTERNET`, `ACCESS_NETWORK_STATE`, `RECORD_AUDIO`, `MODIFY_AUDIO_SETTINGS`, `POST_NOTIFICATIONS`).
  - Created `PermissionService` with `DevicePermissionService` (`permission_handler`) and testable `FakePermissionService`.
  - 5 unit tests passing. Committed (`f63b996`) and pushed to `origin/main`.
- [x] **Task 2.2 - Part B (Hour 9):** TalkBridge App Shell & Navigation:
  - Built Material 3 dark theme (`AppColors` & `AppTheme`).
  - Implemented `MainNavigationShell` with 3 core tabs (Call, History, Settings).
  - Built `CallHomeScreen`, `HistoryScreen`, and `SettingsScreen`.
  - Replaced starter test with 5 comprehensive widget tests (10 tests total passing).
  - Debug APK compiled cleanly in 54.7s.
  - Committed and pushed to `origin/main`.
- [x] **Task 2.3 (Hour 10):** FastAPI Backend Foundation:
  - Created modular backend structure in `services/backend/app/`.
  - Configured reproducible dependencies using `uv` (`pyproject.toml`, `uv.lock`).
  - Implemented `Settings` via Pydantic Settings with safe local defaults and optional external credentials.
  - Implemented `GET /health` returning required JSON schema (`{"status": "ok", "service": "talkbridge-backend", "version": "0.1.0"}`) at root and `/api/v1/health`.
  - Implemented `GET /health/ready` distinguishing process readiness from external dependencies.
  - Structured error responses and restricted CORS (no wildcard `*`).
  - 11 automated pytest tests passing cleanly.
  - Local server startup and probe verified on `http://127.0.0.1:8000/health`.
- [x] **Task 2.4 (Hour 11):** PostgreSQL Database Foundation and Live Migrations:
  - Implemented all 6 SQLAlchemy models matching Document 05 (`app_devices`, `device_push_tokens`, `user_preferences`, `call_sessions`, `call_events`, `webhook_events`).
  - Created Alembic environment and revision `001_initial_schema`.
  - Connected to live development Supabase PostgreSQL 17.12 database.
  - Executed live migration (`uv run alembic upgrade head`) creating all 6 tables, primary keys, foreign keys with cascades, language constraints, room uniqueness, and partial indexes.
  - Enabled Row Level Security (RLS) on all 6 tables to prevent unauthorized public PostgREST API access.
  - Verified 27/27 automated tests passing, including live transactional integration tests verifying PostgreSQL check constraints and alembic versioning.
- [x] **Task 2.5 (Hour 12):** Typed API Contracts, Development Quality Automation and Local Run Instructions:
  - Created forward-only Alembic migration `002_enable_rls` ensuring reproducible RLS across all 6 tables in revision history.
  - Applied `002_enable_rls` live to Supabase PostgreSQL (`alembic current` -> `002_enable_rls (head)`).
  - Implemented typed Pydantic v2 schemas for preferences, device registration, calls, and structured errors.
  - Configured Ruff linting and formatting; reformatted all backend files cleanly with zero lint errors.
  - Resolved `StarletteDeprecationWarning`; organized test suite with pytest markers.
  - Full test suite: 39 tests passing with 0 warnings (33 credential-independent unit tests, 6 live PostgreSQL integration tests).
  - Created GitHub Actions workflow `.github/workflows/backend-ci.yml`.
  - Comprehensive local development instructions added to `services/backend/README.md`.
- [x] **Task 3.1 (Hour 13):** Android Onboarding, Language-Pair Selection and Persistent Preferences:
  - Added `shared_preferences: ^2.5.3` and built typed model `LanguagePreferences` (Tamil `ta-IN` ↔ Telugu `te-IN`).
  - Implemented `LocalPreferencesRepository` with non-blocking async IO and fallback recovery.
  - Built `PreferencesController` and `PreferencesScope` for reactive state sync across Call and Settings screens.
  - Implemented `WelcomeScreen` first-run onboarding with native language chips (`தமிழ்` / `తెలుగు`) and language swap.
  - Implemented first-launch vs. subsequent launch gate in `TalkBridgeApp` with loading spinner and error retry recovery.
  - Synchronized language selection across `CallHomeScreen` and `SettingsScreen` with interactive swap actions.
  - Verified telephony boundary: zero fake calls, zero premature permission requests.
  - 34 automated unit and widget tests passing cleanly (`flutter test`).
  - Static analysis clean: `dart analyze lib test` (0 errors, 0 warnings, 0 lints).
  - Compiled Android debug APK cleanly: `build\app\outputs\flutter-apk\app-debug.apk` (Application ID: `com.talkbridge.prototype`).
- [x] **Task 3.2 (Hour 14):** Dialpad, Phone Number Input Validation and E.164 Normalization:
  - Implemented `PhoneNumberValidator` and `PhoneNumberValidationResult` enforcing v1 Indian mobile numbering rules (+91).
  - Supported common formats (10-digit, +91, internal spaces, separators, trunk prefix `0`, un-prefixed `91`).
  - Implemented canonical E.164 normalization (`+919876543210`) and 5+5 display formatting (`+91 98765 43210`).
  - Built modular `Dialpad` widget with accessible touch targets ($\ge 48$dp) connected to `TextEditingController`.
  - Improved `CallHomeScreen` with country code indicator (`🇮🇳 +91`), clear button, dialpad/keyboard toggle, real-time validation badges, and Caller ID disclosure notice.
  - Call button strictly validates input: blocks invalid numbers without fake calls; valid numbers show honest "Telephony Not Configured" explanation with verified destination.
  - 14 validator unit tests + 11 widget tests passing (52 total project tests passing).
  - Static analysis clean: `dart analyze lib test` (0 issues).
  - Debug APK compiled successfully in 88.9s.
- [x] **Task 3.3 (Hour 15):** Active Call Screen and Explicit Call-State View Model:
  - Strongly typed immutable call models: `CallStatus` (all 11 Document 03 states), `TranslationMode`, `CallDirection`, and `CallSession`.
  - Event-driven `CallController` (`ChangeNotifier`) acting as explicit state machine with transition validation, ticker duration counter, and late-event rejection.
  - Defined `CallService` interface with `UnavailableCallService` (production default) and `FakeCallService` (test only).
  - Built `ActiveCallScreen` following Material 3 Dark theme with direction and status badge, counterpart number, duration counter, native Tamil/Telugu language pair card, failure/expired alerts, live captions area, translation toggle, and pending audio controls.
  - Verified telephony boundary: zero simulated calls, zero fake audio waveforms.
  - Fixed preliminary Hour 14 checks: phone number validator regression test for national 91 numbers; updated caller ID disclosure notice.
  - 76 total automated tests passing cleanly (`flutter test`).
  - Static analysis clean: `dart analyze lib test` (0 issues).
  - Compiled Android debug APK cleanly in 70.3s (`build\app\outputs\flutter-apk\app-debug.apk`).
- [x] **Task 3.4 (Hour 16):** Secure Local Preference Storage & Demo Device Registration UI/Service:
  - Implemented backend endpoints `POST /v1/devices/register` and `GET /v1/devices/{id}` with anonymous UUID v4 installation identity and HMAC credential tokens.
  - Added 7 backend unit tests covering registration, idempotency, E.164 phone formatting, validation, and nonexistent lookups (40 total backend tests passing).
  - Backend lint and format clean (`ruff check .`, `ruff format --check .`).
  - Implemented pure Dart UUID v4 generator with zero third-party dependencies (`uuid_generator.dart`).
  - Implemented `DeviceIdentity` immutable model and `LocalDeviceIdentityRepository` with `SharedPreferencesAsync` persistence and headless test fallback.
  - Implemented `DeviceRegistrationService` contract, `HttpDeviceRegistrationService` client, and `FakeDeviceRegistrationService`.
  - Implemented `DeviceController` (`ChangeNotifier`) and `DeviceScope` for dependency injection.
  - Enhanced `SettingsScreen` with **DEVICE & NETWORK IDENTITY** card: displays anonymous installation ID, registration status badge, backend device ID, assigned bridge DID, and register/sync actions.
  - 20 new mobile unit and widget tests added (96 total Flutter mobile tests passing).
  - Flutter static analysis clean (`dart analyze lib test` -> 0 issues).
  - Debug APK compiled cleanly in 90.1s (`build\app\outputs\flutter-apk\app-debug.apk`).
- [x] **Task 3.4B (Checkpoint A - Security Hardening):** Device Registration Hardening and Secure Credential Storage:
  - Cryptographic HMAC-SHA256 device tokens (`tb_dev.<payload_b64>.<sig_b64>`) with Bearer auth dependency (`get_current_device`).
  - Strict ownership check on `GET /v1/devices/{device_id}`: callers accessing another device receive `403 Forbidden`.
  - Re-registration of existing `installation_id` requires valid existing Bearer token; unauthorized callers receive `403 Forbidden`.
  - Offline registration mock strictly gated to `settings.environment == "development"`.
  - `SecureCredentialStore` abstraction created (`FlutterSecureCredentialStore` via `flutter_secure_storage` and `FakeSecureCredentialStore`).
  - Segregated `deviceToken` into secure storage with automated legacy plaintext token migration and scrubbing.
  - Headless test protection: 100ms timeout fallback preventing `pumpAndSettle` hangs in widget test harnesses.
  - 11 backend device tests passing; 99 mobile tests passing. Committed (`f143a91`) and pushed to `origin/main`.
- [x] **Task 3.5 (Checkpoint B - Hours 17–18):** Authenticated Firebase Cloud Messaging Foundation:
  - Firebase SDK integrated (`firebase_core: ^3.13.0`, `firebase_messaging: ^15.2.5`).
  - Conditional Google Services Gradle plugin resolution (`if (file("google-services.json").exists())`) preventing build failures when unconfigured.
  - Typed `IncomingCallPayload` model with structured validation.
  - `NotificationService` contract with `FirebaseNotificationService` (graceful fallback) and `FakeNotificationService`.
  - Backend `POST /v1/devices/{device_id}/push-token` with Bearer auth, device ownership check, SHA-256 token hashing, and Fernet AES-CBC encryption.
  - 15 backend device & push token tests passing; 105 mobile tests passing. Committed (`f9a7215`) and pushed to `origin/main`.
- [x] **Task 3.6 (Checkpoints C & D - Hours 19–20):** LiveKit Media Room Isolation & Client Connection Foundation:
  - Strict two-room isolation enforced: `tb-call-{session_id}-app` vs `tb-call-{session_id}-pstn` — never mixed or bridged directly.
  - Backend `LiveKitService` (`livekit-api`): least-privilege `AccessToken` scoped strictly to `tb-call-{session_id}-app` with 15-minute TTL, zero admin permissions.
  - Backend `POST /v1/calls/token` endpoint with device authentication and session participant verification.
  - Mobile `livekit_client: ^2.14.0` integrated; `LiveKitConnectionService` contract with `DefaultLiveKitConnectionService` and `FakeLiveKitConnectionService`.
  - Connection status stream (`LiveKitConnectionStatus`), remote tracks stream (`LiveKitTrackInfo`), microphone toggle.
  - 5 backend call tests passing (53 non-integration backend tests passing, 6 integration tests deselected).
  - 6 mobile LiveKit tests passing (111 mobile tests passing).
  - Clean static analysis: `dart analyze lib test` (0 issues), `ruff check .` (0 issues).
  - Android debug APK compiled successfully in 454.9s (`build\app\outputs\flutter-apk\app-debug.apk`, 204.98 MB, App ID: `com.talkbridge.prototype`).
  - Committed (`c6ff5a9`) and pushed to `origin/main`.
- [x] **Task 3.7 (Checkpoint A & B - Hours 21–22):** Security Hardening, Token Strictness & LiveKit Audio Transport:
  - `google-services.json` placed in `.gitignore` and verified for `com.talkbridge.prototype`.
  - Strict backend token issuance with `401 Unauthorized`, `403 Forbidden`, `404 Not Found`, and `410 Gone` (no mock bypasses).
  - Removed in-memory insecure storage fallbacks; sanitized push payloads to forbid transcripts and token leaks.
  - Mobile audio publishing: contextual mic permissions via `PermissionService`, track publication to `tb-call-{session_id}-app`.
  - Audio output routing: speakerphone vs. earpiece toggling via `AudioManager.instance.setSpeakerOutputPreferred`.
  - Reactive mic and speakerphone streams (`microphoneStateStream`, `speakerphoneStateStream`).
  - Committed (`1c38d9e` & `563ccc8`) and pushed to `origin/main`.
- [x] **Task 3.8 (Checkpoint C - Hours 23–24):** Real Call-State Integration & LiveKit Event Orchestration:
  - Decoupled WebRTC room connectivity from authoritative PSTN answer events in `CallController`.
  - Transport state progress flags in `CallSession`: `isDeviceAuthenticated`, `isRoomTokenIssued`, `isWebRtcConnected`, `isPstnRinging`, `isPstnAnswered`, `isWorkerReady`, `isSpeakerphoneOn`, `isMicrophoneMuted`.
  - Interactive mic mute and speakerphone controls in `ActiveCallScreen`.
  - Clean lifecycle teardown on disconnect and rejection of late transport events on terminated sessions.
  - 123 mobile automated tests passing (`flutter test`).
  - Static analysis: `flutter analyze` reports `No issues found!` (0 errors, 0 warnings, 0 lints).
  - Android debug APK compiled successfully: `apps/mobile/build/app/outputs/flutter-apk/app-debug.apk` (228 MB, 102.1s).
  - Committed (`842cde7`) and pushed to `origin/main`.
- [x] **Task 4.1 (Sprint 4 Checkpoints 1–4 - Hours 25–30):** Exotel SIP Gateway, Call Control Plane, Verified Webhooks & Two-Room Passthrough Bridge:
  - Exotel gateway (`app/services/exotel_service.py`) & LiveKit SIP gateway (`app/services/livekit_service.py`) with strict config validation, timeouts, and Trial-account missing-entitlement detection.
  - Authenticated PSTN call control plane (`POST /v1/calls/outgoing`, `GET /v1/calls/{id}`, `POST /v1/calls/{id}/accept|decline|mode|end`) with E.164 validation, allowlist, rate limit, single-active-call invariant, and `Idempotency-Key` replay protection.
  - Terminal status alignment in `/v1/calls/token`: fixed invalid `cancelled`/`completed` check to match PostgreSQL constraint (`ended`, `failed`, `expired`).
  - Verified webhook ingestion (`POST /v1/webhooks/livekit` via JWT/SHA-256 `WebhookReceiver`, `POST /v1/webhooks/exotel` via shared token + HTTPS enforcement), replay guards, deduplication, and terminal-state protection.
  - Python two-room passthrough bridge worker (`services/worker/` with `livekit==1.3.0`) enforcing `-app` / `-pstn` room isolation, echo prevention, fail-closed `TRANSLATED` guard, and clean teardown.
  - 74 backend unit tests + 6 live PostgreSQL integration tests passing; 10 worker tests passing; 123 Flutter tests passing (`flutter analyze` clean).
  - Committed (`423d98d`, `9e0e0ca`, `83aa83b`, `d589849`) and pushed to `origin/main`.
- [x] **Task 5.1 (Sprint 5 - Hours 37–66 Core AI Pipeline):** Real-Time Sarvam Interpretation Engine & LiveKit Worker Integration:
  - LiveKit Cloud two-room synthetic passthrough & `TRANSLATED` bridge verified across `tb-call-{id}-app` and `tb-call-{id}-pstn`.
  - `SaarasSttClient` (`saaras:v4`, `wss://api.sarvam.ai/speech-to-text-realtime/ws`, 16 kHz `linear16`, VAD endpointing, reconnects, deduplication).
  - `MayuraTranslationClient` (`mayura:v1`, `ta-IN <-> te-IN`, per-direction ordering locks, 429/timeout retries, no English pivot fallback).
  - `BulbulTtsClient` (`bulbul:v4-flash`, `linear16` @ 22050 Hz -> 48 kHz PCM, valid Tamil/Telugu personas, cancellation).
  - `BidirectionalInterpreterWorker` + `PipelineMetricsTracker` + backend `worker_ready` mode gate.
  - Live Sarvam + LiveKit Cloud synthetic voice E2E verified (`end_to_end_p50=2041.85 ms`, `0` raw audio leaks).
  - 25 worker tests passing; 80 backend tests passing (74 unit + 6 live DB); 123 Flutter tests passing.
  - Committed (`e33427c`, `e776276`, `233142e`, `81ed223`, `f0403dd`) and pushed to `origin/main`.

- [x] **Task 6.1 (Sprint 6 — Dual Calling Modes + Call Control):**
  - Dual call transports (`internet` via `-app` <-> `-peer` rooms; `regular_number` via `-app` <-> `-pstn` rooms) with Alembic `003_dual_call_invitations` applied live to Supabase PG 17.12 (7 RLS tables).
  - Privacy-first user discovery via rotatable `TB-XXXX-XXXX` invite codes, expiring one-time invitations, role-scoped LiveKit JWTs, worker coordinator, dual AI translation consent gates, and `HttpCallService` + `CallSignallingController` mobile UI.
  - Eliminated LiveKit Python SDK `livekit_ffi` unknown-handle warning via `unpublish_track -> room.disconnect -> AudioSource.aclose` teardown ordering (`0` warnings observed live on LiveKit Cloud).
  - Verified Flutter `127/127` tests (`flutter analyze` clean, `app-debug.apk` `232,272,290` bytes), Worker `29/29` tests, and Backend `87/87` tests (`81` unit + `6` live DB integration).

- [x] **Task 9.1 (Sprint 9 — Final Software Integration & Release Engineering):**
  - Integrated dual calling modes (Mode A Internet + Mode B Regular Number), CallStyle notifications, 5-state consent separation, Docker container configurations, and release APK compilation (`apps/mobile/build/app/outputs/flutter-apk/app-release.apk`, 100,008,350 bytes, SHA-256 verified in `docs/release/RELEASE_MANIFEST.md`).
  - Full automated suite: 139 Flutter tests, 96 backend tests, 31 worker tests passing (266 total automated tests).
  - Bilingual 40-utterance evaluation corpus created in `docs/release/EVALUATION_CORPUS_40.csv` and 10 pickup task scenarios in `docs/release/PICKUP_TASK_EVALUATION.md`.

- [x] **Task 10.1 (MVP Milestone Closure — Physical Hardware Demonstration):**
  - **Status:** **`USER_VERIFIED_HARDWARE_PASS`** (owner-confirmed).
  - Demonstrated on two physical Android smartphones communicating with FastAPI backend via HTTPS tunnel.
  - Device registration and `TB-XXXX-XXXX` invite code discovery successfully executed.
  - Mode A Internet Call connected over WebRTC (`tb-call-{id}-app` and `tb-call-{id}-peer`).
  - Bidirectional Tamil (`ta-IN`) ↔ Telugu (`te-IN`) speech translation verified live in both directions.
  - Live captions synchronized via data channel and audible Bulbul TTS speech heard on devices.
  - Official closure report published: [`docs/release/TALKBRIDGE_MVP_CLOSURE_REPORT.md`](docs/release/TALKBRIDGE_MVP_CLOSURE_REPORT.md).

---

## 3. Pending Milestones & Blockers in Phases 4–8

- [x] **Physical Device Internet Calling Validation (Mode A):** **COMPLETE (`USER_VERIFIED_HARDWARE_PASS`)** — Owner confirmed live two-phone Internet Call translation on real Android hardware.
- [ ] **Exotel Dynamic SIP Trunk Provisioning (Mode B):** Exotel account is `Trial` (`api.exotel.com`) and rejects `/v2/accounts/{sid}/trunks` with HTTP 400 (`Exotel API Version v2 not supported`). Requires KYC upgrade / Dynamic SIP enablement & LiveKit inbound/outbound SIP trunk provisioning before Mode B can place calls to cellular telephones.
- [ ] **Quantitative Speech Latency Benchmarking:** Physical ear-to-ear human latency benchmarking across mobile networks (synthetic E2E p50=2041.85 ms verified).

---

## 4. External Provider Blockers & Dependencies

| Provider | Requirement | Blocker Status | Mitigation |
|---|---|---|---|
| **Exotel** | KYC verification, Exophone DID, Dynamic SIP v2 trunk | **BLOCKED BY PROVIDER (Trial Account)** — HTTP 400 on `/v2/.../trunks`; 1 Exophone detected | `ExotelGateway`, `CallSessionService`, and `FakeExotelGateway` allow full offline development and testing while awaiting upgrade. |
| **LiveKit Cloud** | Project URL, API Key, API Secret, SIP Trunks | **MEDIA VERIFIED LIVE (PASS) / SIP TRUNKS UNPROVISIONED (0 trunks)** | Two-room WebRTC passthrough & `TRANSLATED` AI bridge verified live on Cloud; SIP trunks await Exotel SIP details. |
| **Sarvam AI** | Saaras v4 Realtime STT, Mayura v1, Bulbul v4 Flash | **VERIFIED LIVE (PASS)** | End-to-end `ta-IN <-> te-IN` voice pipeline verified live on real Sarvam endpoints and physical Android phones. |
| **Firebase** | FCM project & `google-services.json` | **Configured & Verified** | Project `talkbridge-app-9414b` verified with package `com.talkbridge.prototype`; `.gitignore` enforced. |

---

## 5. Next Immediate Action

Post-MVP Roadmap & Next Milestone:
1. Upgrade **Exotel** from Trial to commercial plan, enable **Dynamic SIP Trunking v2**, and provision LiveKit SIP trunks for Mode B Regular Number PSTN testing.
2. Deploy backend container (`Dockerfile` / `docker-compose.yml`) to permanent HTTPS hosting target (e.g. Cloud Run / Render) with `--workers 1`.
3. Configure `FCM_SERVICE_ACCOUNT_JSON` in production environment for live server push dispatch.
4. Generate production release keystore (`apps/mobile/android/key.jks` + `key.properties`) for official signed Play Store packaging.
