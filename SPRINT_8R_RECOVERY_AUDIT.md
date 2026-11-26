# TalkBridge — Sprint 8R Recovery Audit

**Audit Date:** 2026-11-26  
**Baseline Commit:** `08f5a3d`  
**Purpose:** Reconcile the accelerated sprint sequence with the original 120-hour roadmap (`TalkBridge_Vibe_Coding_Docs/docs/06_IMPLEMENTATION_PLAN.md` & `HOUR_BY_HOUR_120H.md`) after Sprint 8 accidentally implemented Phase 9 (Hours 85–96) before formally completing PSTN readiness.

---

## 1. Features Already Implemented and Tested
- **Sprint 1–4 Foundations:** Monorepo, FastAPI control plane, PostgreSQL + Alembic (`001`–`003`), device registration + Bearer auth, LiveKit room isolation (`-app` / `-peer` / `-pstn`), signed LiveKit & Exotel webhook verification, Flutter app shell, dialpad, and `CallController` state machine.
- **Sprint 5 (AI Engine):** `SarvamSaarasSttClient` (Saaras v4 WS), `MayuraTranslateClient` (`ta-IN <-> te-IN`), `SarvamBulbulTtsClient` (Bulbul v4 Flash WS), and `BidirectionalInterpreterWorker` two-room audio bridge (`30` worker tests passing).
- **Sprint 6 (Dual Calling Modes):** Separate `call_type` (`internet` | `regular_number`) and `mode` (`passthrough` | `translated`), Mode A invite/accept/decline/cancel lifecycle, and dual-mode UI in Flutter (`CallHomeScreen` + `ActiveCallScreen`).
- **Sprint 7 (Production-Path Integration):** `InProcessWorkerCoordinator` subprocess supervision, `WorkerControlServer` (`tb_wrk.*` Bearer + `seq` + `request_id` replay protection), `WORKER_AUTH_SECRET` isolation, LiveKit `list_room_participants` presence reconciliation, `tb.captions` data channel, `AppConfig` HTTPS enforcement, `FcmHttpV1PushDispatcher` + encrypted `token_ciphertext`, and live 20-step E2E Internet Call verification (`E2E_RESULT=PASS`).

## 2. Features Implemented but Incompletely Integrated
- **Outgoing Regular Number Call (`services/backend/app/services/call_session_service.py`):** `initiate_outgoing_call` originates the LiveKit SIP participant when `LIVEKIT_SIP_OUTBOUND_TRUNK_ID` is set, **but does not start the per-call interpreter worker (`worker_coordinator.start_worker`)** and does not run unified provider readiness diagnostics.
- **Incoming PSTN Accept/Decline/End (`call_session_service.py`):** `accept_call_session` and `decline_or_end_call` need to consistently start/attach the `regular_number` worker on accept and stop the worker on decline/end/webhook hangup.
- **Deployment Container (`Dockerfile`, `docker-compose.yml`):** Exists at repo root, but lacks `.dockerignore`, non-root user, `HEALTHCHECK`, and `worker_manager.py` ignores `WORKER_SERVICE_DIR` (hardcoding `parents[3] / "worker"`).

## 3. Features Blocked Solely by Exotel / External Provisioning
- **Exotel Dynamic SIP Trunking v2:** Trial account returns `HTTP 400` on `/v2/.../trunks` (`ENTITLEMENT_UNAVAILABLE`). No live PSTN trunking or billable telephone calls can run until upgraded/entitled.
- **LiveKit Cloud SIP Trunks & Dispatch Rules:** LiveKit media rooms are active, but 0 SIP trunks are provisioned because Exotel SIP edge host/credentials are missing.
- **Live Server FCM Push:** `FcmHttpV1PushDispatcher` is implemented and unit-tested, but `FCM_SERVICE_ACCOUNT_JSON` is not configured in `.env` (`CONFIGURATION_BLOCKED`).

## 4. PSTN Functionality Genuinely Missing in Code
- **Unified Provider Readiness Diagnostic Service:** `exotel_service.py` and `livekit_service.py` have separate probes, but lack a combined inbound + outbound PSTN readiness diagnostic service (credentials, DID, SIP entitlement/transport, LiveKit inbound/outbound trunks, dispatch rules, callback URL, allowlist, and consent readiness) and diagnostic endpoint.
- **Inbound Ordinary-Phone DID Bootstrap (`webhook_service.py`):** `process_livekit_webhook` currently returns `ignored` when `session is None`. Missing: authenticated inbound SIP call bootstrap from LiveKit SIP webhook -> DID-to-device resolution -> idempotent `CallSession` creation (`waiting_for_app`) -> push/signalling alert -> reject unknown/inactive DIDs.
- **Audible PSTN AI Disclosure & Verifiable Consent Gate:** Missing server-tracked disclosure publication (`POST /v1/calls/{call_id}/disclosure` or worker-delivered audio disclosure) and explicit DTMF/worker-confirmed consent capture for `regular_number` calls, plus `regular_number` worker startup/teardown wiring.
- **Android Native CallStyle / PSTN Incoming Notification Parity:** `NotificationService` and `MainActivity` / `AndroidManifest.xml` need audit and safe CallStyle notification support for incoming calls.

## 5. Phase 9 Functionality Requiring Correction
- **Hours 89–90 (Location Sharing):** `active_call_screen.dart` currently opens a generic `https://www.google.com/maps/search/?api=1&query=My+Location` URL instead of obtaining actual device coordinates, building a coordinate-specific Maps URL, and offering Share Sheet + Copy Link.
- **Hours 85–88 (Local Transcript Privacy):** `SqfliteTranscriptRepository` uses unencrypted SQLite without an opt-in privacy toggle, without `close()`, and `AndroidManifest.xml` does not set `android:allowBackup="false"` to prevent unencrypted cloud backup of local transcripts.
- **Release Build Preparation:** `flutter build apk --release --no-pub` was cancelled mid-R8 during the prior run and was not verified to completion.

## 6. Final Hardware & Release Tasks Belonging to Sprint 9
- Physical two-phone Android testing (`flutter run` on real devices, mic/speaker audition, Wi-Fi/cellular handoff).
- 20-utterance human Tamil ↔ Telugu corpus evaluation and p50/p90 latency benchmarking.
- Android Doze mode FCM wakeup audit on physical OEM devices.
- Production release keystore signing (`key.properties`) and live cloud hosting deployment.
