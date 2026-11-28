# TalkBridge — Sprint 9 Release Checklist & Roadmap Reconciliation (Hours 97–120)

**Baseline Commit:** `81b4d9f`  
**Sprint:** Accelerated Sprint 9 — Final Software Integration, Release Engineering & Demo Readiness  
**Target:** Preserve both **Mode A (Internet Call)** and **Mode B (Regular Number Call)** while completing all software, security, release, and evaluation deliverables independent of physical Android hardware and paid Exotel upgrades.

---

## Status Legend

- `UNIT_TESTED`: Implemented and verified with automated unit/widget tests.
- `INTEGRATION_VERIFIED`: Verified against real cloud dependencies (Supabase PG, LiveKit Cloud, Sarvam AI) or Docker runtime.
- `RELEASE_BUILT`: Reproducible Android release APK built and verified (artifact size + SHA-256).
- `DEPLOYED_VERIFIED`: Live public HTTPS deployment verified (pending hosting target).
- `USER_VERIFIED_HARDWARE_PASS`: Physical two-phone Android test confirmed by repository owner for Mode A Internet Calling (bidirectional Tamil ↔ Telugu translation, device registration, and synchronized captions).
- `HARDWARE_PENDING`: Software/scripts ready; requires 2 physical Android phones (`adb devices`) for final execution.
- `PROVIDER_BLOCKED`: Blocked solely by external provider entitlement (Exotel Trial rejects Dynamic SIP v2 with HTTP 400; 0 LiveKit SIP trunks).
- `CONFIGURATION_BLOCKED`: Software ready; requires user-provided credentials/keys (`FCM_SERVICE_ACCOUNT_JSON`, release keystore `key.jks`).

---

## Hours 97–120 Mapping

| Hour | Roadmap Milestone | Implementation / Artifact | Automated / Cloud Status | Remaining Blocker |
|---:|---|---|---|---|
| 97–100 | 20-utterance Tamil ↔ Telugu corpus & 20-utterance Telugu ↔ Tamil evaluation | `docs/release/EVALUATION_CORPUS_40.csv`, `services/worker/tests/test_acceptance_harness.py` | `UNIT_TESTED` (synthetic harness) / `USER_VERIFIED_HARDWARE_PASS` (Owner-confirmed phone test) | Formal 40-utterance statistical scoring across varied accents |
| 101–102 | Noisy environment & accent robustness testing | `docs/release/HARDWARE_TEST_CHECKLIST.md` | `HARDWARE_PENDING` | Requires physical microphone & speaker acoustic testing |
| 103–104 | 10 practical pickup-task evaluation scenarios | `docs/release/PICKUP_TASK_EVALUATION.md` | `HARDWARE_PENDING` | Live multi-scenario evaluation |
| 105–106 | End-to-end p50 / p90 latency benchmarking | `services/worker/tests/test_acceptance_harness.py` (synthetic timing) | `INTEGRATION_VERIFIED` (synthetic) / `HARDWARE_PENDING` (human) | Physical dual-phone ear-to-ear latency benchmarking run |
| 107–108 | Android Doze mode & background FCM wakeup audit | `MainActivity.kt`, `AndroidManifest.xml`, `notification_service.dart` | `UNIT_TESTED` / `CONFIGURATION_BLOCKED` (`FCM_SERVICE_ACCOUNT_JSON`) / `HARDWARE_PENDING` | Live FCM server key + multi-OEM phone test |
| 109–112 | Final UI polish, Tamil/Telugu typography, honest error states | `apps/mobile/lib/screens/`, `apps/mobile/test/` | `UNIT_TESTED` | None |
| 113–115 | Release APK signing, R8/ProGuard verification, checksum manifest | `apps/mobile/android/app/build.gradle.kts`, `docs/release/RELEASE_MANIFEST.md` | `RELEASE_BUILT` (unsigned/debug-fallback until `key.properties` provided) | User-created `key.jks` + `key.properties` for production signing |
| 116–118 | Container build, runtime health check, HTTPS deployment runbook | `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `docs/release/DEPLOYMENT_GUIDE.md` | `INTEGRATION_VERIFIED` (local Docker) / `DEPLOYED_VERIFIED` pending host | Public HTTPS hosting target |
| 119–120 | Demo script, troubleshooting, rollback, final archive | `docs/release/*`, `IMPLEMENTATION_COVERAGE.md`, `PROJECT_STATUS.md`, `BUILD_LOG.md` | `IMPLEMENTED` / `USER_VERIFIED_HARDWARE_PASS` (Mode A 2-phone demo verified) | Mode B regular number phone calls pending Exotel SIP |

---

## Sprint 9 Checkpoint Tracking

- [x] **CP0:** Complete Repository Audit & `SPRINT_9_RELEASE_CHECKLIST.md`
- [x] **CP1:** Complete Dual-Mode Incoming Call Integration (`CallSignallingController` + UI, commit `9f84d73`)
- [x] **CP2:** Native Android `CallStyle` Corrections (distinct Answer/Decline intents, channels, cancellation, commit `70a0718`)
- [x] **CP3:** Inbound SIP Routing Validation (LiveKit dispatch room matching without fabricated UUID assumption, commit `e29295e`)
- [x] **CP4:** Complete PSTN Consent Pipeline (5-state separation + trusted DTMF/worker consent, commit `0e822b9`)
- [x] **CP5:** Deployment Build & Runtime Validation (`docker compose build` + `up` + `/health` + worker lifecycle, commit `acbf2d4`)
- [x] **CP6:** Firebase Configuration Readiness Audit (inbound PSTN push dispatch + secrets audit, commit `a8aff56`)
- [x] **CP7:** Release APK Build & Signing (`flutter build apk --release` + SHA-256 manifest, commit `2b2a3c2`)
- [x] **CP8:** Privacy, Security & Local History Audit (GDPR zero-cloud-storage + local opt-in audit, commit `531a3bf`)
- [x] **CP9:** Non-Hardware Acceptance Testing & 40-Utterance / 10-Task Evaluation Templates (commit `f21c593`)
- [x] **CP10:** Final UI Polish & Release/Demo Runbook (commit `8888a47`)
- [x] **CP11:** Final Quality Gate (Flutter 139 tests + Backend 96 tests + Worker 31 tests + Docker verified)
- [x] **CP12:** Release & Demo Package (`docs/release/` complete)
- [x] **CP13:** Original Roadmap Reconciliation & Mandatory Final Report
- [x] **CP14:** Official Internet Calling MVP Closure & Real-Device Validation ([TALKBRIDGE_MVP_CLOSURE_REPORT.md](docs/release/TALKBRIDGE_MVP_CLOSURE_REPORT.md) — Result: **INTERNET CALLING MVP: USER-VERIFIED WORKING PROTOTYPE** / `USER_VERIFIED_HARDWARE_PASS`)
