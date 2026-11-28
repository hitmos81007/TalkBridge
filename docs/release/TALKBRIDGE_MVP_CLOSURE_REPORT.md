# TalkBridge — Internet Calling MVP Closure Report

**Document Date:** 2026-11-28  
**Milestone Result:** **INTERNET CALLING MVP: USER-VERIFIED WORKING PROTOTYPE**  
**Evaluation Classification:** `USER_VERIFIED_HARDWARE_PASS`  
**Author / Contributor:** Darshini Sankar (`darshini6-ai`)  
**Repository:** [hitmos81007/TalkBridge](https://github.com/hitmos81007/TalkBridge)  

---

## 1. Executive Summary

TalkBridge is a hybrid real-time voice translation mobile application and cloud infrastructure built to enable bidirectional speech communication between Indian language speakers (specifically Tamil `ta-IN` and Telugu `te-IN`). 

Following the completion of accelerated engineering sprints (Sprints 1 through 9), the repository owner conducted physical dual-device tests using two real Android smartphones. Both devices successfully registered with the backend, exchanged `TB-XXXX-XXXX` invite codes, established a live WebRTC audio call, displayed real-time translated captions on screen, and delivered audible synthesized voice in both translation directions:
- **Tamil (`ta-IN`) → Telugu (`te-IN`):** Verified on physical hardware.
- **Telugu (`te-IN`) → Tamil (`ta-IN`):** Verified on physical hardware.

This report officially closes the **Internet Calling MVP Milestone** as a **USER-VERIFIED WORKING PROTOTYPE**. It details the dual-mode system architecture, software verification status, the physical hardware validation, privacy guarantees, and outlines the external provider prerequisites required before Mode B (Regular Number PSTN Calling) can become operational.

---

## 2. Project Overview & Problem Statement

### 2.1 The Problem
In linguistically diverse environments such as India, language barriers impede daily commerce, healthcare, delivery services, and administrative logistics. Traditional translation applications typically operate in turn-taking walkie-talkie mode or require both parties to sit together facing a shared screen. Existing telephony solutions either do not support regional Dravidian language pairs with low latency or require expensive enterprise telecom infrastructure.

### 2.2 Proposed Solution
TalkBridge provides an accessible, low-latency, voice-first translation experience supporting colloquial Tamil (`ta-IN`) and Telugu (`te-IN`):
1. **Mode A — Internet Call (App-to-App):** Two smartphone users install the Android app and connect over mobile data or Wi-Fi using short, rotatable invite codes (`TB-XXXX-XXXX`). Speech is translated bidirectionally with live synchronized captions.
2. **Mode B — Regular Number Call (App-to-PSTN):** An Android app user calls an ordinary cellular phone user over the cellular network. The remote participant requires no application, no smartphone, and no data connection.

---

## 3. System Architecture & Calling Modes

```
                                      +------------------------------------+
                                      |          FastAPI Backend           |
                                      |  (Control Plane & Auth Bearer)     |
                                      +-----------------+------------------+
                                                        |
                                                        v
                                      +------------------------------------+
                                      |      Supabase PostgreSQL 17        |
                                      |    (7 RLS Tables, Alembic 001-003) |
                                      +-----------------+------------------+
                                                        |
                 +--------------------------------------+--------------------------------------+
                 |                                                                             |
                 v                                                                             v
      [ Mode A: Internet Call ]                                                     [ Mode B: Regular Number ]
+------------------------------------+                                        +------------------------------------+
| Android Handset A (Initiator)      |                                        | Android Handset (TalkBridge App)   |
| LiveKit Room: tb-call-{id}-app     |                                        | LiveKit Room: tb-call-{id}-app     |
+-----------------+------------------+                                        +-----------------+------------------+
                  |                                                                             |
                  |                                                                             |
                  v                                                                             v
+------------------------------------+                                        +------------------------------------+
| Python Interpreter Worker          |                                        | Python Interpreter Worker          |
| - Saaras v4 Realtime STT (16 kHz)  |                                        | - Audible Disclosure Gate          |
| - Mayura v1 Translate (ta <-> te)  |                                        | - DTMF / Participant Consent Gate  |
| - Bulbul v4 Flash TTS (48 kHz PCM) |                                        | - Two-Room Isolated Audio Bridge   |
+-----------------+------------------+                                        +-----------------+------------------+
                  |                                                                             |
                  |                                                                             v
                  v                                                           +------------------------------------+
+------------------------------------+                                        | LiveKit SIP Gateway & Exotel DID   |
| Android Handset B (Recipient)      |                                        | LiveKit Room: tb-call-{id}-pstn    |
| LiveKit Room: tb-call-{id}-peer    |                                        +-----------------+------------------+
+------------------------------------+                                                          |
                                                                                                v
                                                                              +------------------------------------+
                                                                              | Ordinary Cellular Phone            |
                                                                              | (No Internet / No App Required)    |
                                                                              +------------------------------------+
```

### 3.1 Mode A — Internet Calling Architecture
- **Room Isolation:** Handset A connects to `tb-call-{session_id}-app`, while Handset B connects to `tb-call-{session_id}-peer`. The participants are never placed into the same WebRTC room directly.
- **Worker Bridge:** A dedicated subprocess managed by `InProcessWorkerCoordinator` joins both rooms. It captures audio from Handset A, streams it to Sarvam Saaras v4 STT via WebSocket, submits transcript text to Sarvam Mayura v1 for colloquial translation, converts translated text into speech via Sarvam Bulbul v4 Flash TTS, and publishes the synthesized PCM audio into Handset B's room (and vice versa).
- **Data Channel Captions:** Live transcription and translation segments are dispatched via the `tb.captions` WebRTC data channel directly to the mobile clients for on-screen display without server persistence.

### 3.2 Mode B — Regular Number Calling Architecture
- **PSTN Telephony Leg:** Connects an Android app user (`tb-call-{session_id}-app`) to a standard cellular phone (`tb-call-{session_id}-pstn`) via LiveKit SIP Gateway and Exotel Exophone virtual DID.
- **Mandatory Consent & Disclosure:** Before translation can activate, the system delivers an automated audible disclosure informing the phone recipient that the call is being translated by AI. Translation remains paused until explicit consent is registered.
- **Current Operational Status:** Software complete and architecturally wired, but **`PROVIDER_BLOCKED`** due to Exotel Trial account limitations (see Section 11).

---

## 4. Core Technology Stack

| Layer | Component | Technologies / Libraries |
|---|---|---|
| **Mobile Client** | Android Application | Flutter 3.50.1, Dart 3.7.0, `livekit_client: ^2.14.0`, Material 3 Dark Theme |
| **Control Plane** | Backend REST API | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, `uv` package manager |
| **Database** | Metadata & Sessions | PostgreSQL 17 (Supabase-hosted), 7 tables with strict Row-Level Security (RLS) |
| **Media Engine** | WebRTC Infrastructure | LiveKit Cloud (SFU, Data Channels, JWT access tokens with 15-min TTL) |
| **Speech-to-Text** | Indian Language STT | Sarvam AI `saaras:v4` Realtime WebSocket (16 kHz linear PCM, VAD endpointing) |
| **Translation** | Dravidian Pair Engine | Sarvam AI `mayura:v1` (Direct Tamil `ta-IN` ↔ Telugu `te-IN`, zero English pivot) |
| **Text-to-Speech** | Streaming Audio TTS | Sarvam AI `bulbul:v4-flash` WebSocket (22.05 kHz -> 48 kHz linear PCM resampled) |
| **Telephony Gateway** | PSTN Trunking (Mode B) | Exotel Dynamic SIP Trunking & LiveKit SIP Gateway (Software wired) |
| **Push Notifications** | Background Alerts | Firebase Cloud Messaging (FCM HTTP v1, CallStyle notifications) |
| **Local Persistence** | On-Device Transcripts | SQLite via `sqflite`, opt-in only, `android:allowBackup="false"` |

---

## 5. Original 120-Hour Roadmap Overview & Sprint History

The project followed the structured 120-hour execution roadmap documented in `TalkBridge_Vibe_Coding_Docs/docs/06_IMPLEMENTATION_PLAN.md` and `HOUR_BY_HOUR_120H.md`:

| Phase | Hours | Scope | Delivery Status |
|---|---:|---|---|
| **Phase 1** | 1–6 | Provider Gate, Monorepo Scaffolding, Toolchains & Secrets | Completed |
| **Phase 2** | 7–18 | App/Backend Foundation, Device Registration, PostgreSQL Migrations | Completed |
| **Phase 3** | 19–24 | LiveKit Android Media Integration & Room Isolation | Completed |
| **Phase 4** | 25–30 | Exotel/LiveKit SIP Trunking Architecture & Webhooks | Software Complete (`PROVIDER_BLOCKED` on Exotel SIP) |
| **Phase 5** | 31–42 | Two-Room Worker Bridge, Call Control Plane & Webhook Verification | Completed |
| **Phase 6** | 43–66 | Real-Time Sarvam AI Pipeline (Saaras / Mayura / Bulbul) | Completed |
| **Phase 7** | 67–72 | Dual Calling Modes (Mode A Internet + Mode B Regular Number) | Completed |
| **Phase 8** | 73–84 | Incoming Signalling, Notification Handlers & Consent FSM | Completed |
| **Phase 9** | 85–96 | Local Storage Hardening, Location Sharing & Reconnect Handling | Completed |
| **Phase 10** | 97–120 | Release Engineering, Evaluation Corpus, Documentation & Verification | Software Complete + Hardware Demonstration Completed |

### Sprint 8R Reconciliation & Sprint 9 Completion
During Sprint 8, advanced Phase 9 features (local encrypted storage options and location sharing) were introduced prior to final PSTN provider resolution. The Sprint 8R recovery audit (`SPRINT_8R_RECOVERY_AUDIT.md`) restored architectural discipline by establishing unified provider diagnostics (`GET /v1/calls/pstn/readiness`), codifying 5-state consent separation, and creating the reproducible container configuration. Sprint 9 concluded all software deliverables, generating a verified release APK, comprehensive documentation, and bilingual evaluation scenarios.

---

## 6. Owner-Confirmed Physical Hardware Validation

Following the Sprint 9 software completion, the repository owner conducted physical device testing using two separate Android smartphones.

### 6.1 Demonstration Overview
- **Evaluation Status:** **`USER_VERIFIED_HARDWARE_PASS`**
- **Test Date:** November 2026
- **Test Environment:** Two physical Android smartphones running the TalkBridge application, communicating with a local FastAPI backend exposed via a secure Cloudflare tunnel.
- **Reporting Origin:** Repository owner (`hitmos81007`), explicitly confirmed.

### 6.2 Key Verification Results
1. **Device Registration & Identity:** Both physical handsets launched the compiled TalkBridge application, contacted the backend over HTTPS, and successfully registered distinct anonymous UUID device identities (`POST /v1/devices/register`).
2. **Invite Code Discovery:** Handset A generated a shareable one-time `TB-XXXX-XXXX` invite code. Handset B inputted this code and established session signaling through the backend.
3. **WebRTC Media Connection:** Handset A connected to `tb-call-{session_id}-app` and Handset B connected to `tb-call-{session_id}-peer` via LiveKit Cloud. Two-way audio was established without cross-room feedback or echo.
4. **Live Translation Pipeline Execution:**
   - **Tamil → Telugu (`ta-IN` → `te-IN`):** When spoken into Handset A in Tamil, Saaras v4 transcribed the utterance, Mayura v1 translated it to colloquial Telugu, Bulbul v4 synthesized Telugu speech, and audio was heard through Handset B's speaker.
   - **Telugu → Tamil (`te-IN` → `ta-IN`):** When spoken into Handset B in Telugu, the reverse translation pipeline transcribed, translated to colloquial Tamil, synthesized, and played out on Handset A.
5. **Live Captions Synchronization:** Simultaneously with audio playback, translated captions were rendered in real time in the application UI via the `tb.captions` data channel.
6. **Backend Connectivity Resolution:** An earlier issue with Android emulator `10.0.2.2` addresses was resolved by rebuilding the APK with `--dart-define=TALKBRIDGE_API_BASE_URL` pointing to the reachable tunnel endpoint.

> [!NOTE]
> The hardware test utilized a temporary Cloudflare tunnel to reach the local development FastAPI backend. This setup validated network reachability and WebRTC media traversal; it is not a permanent cloud deployment.

---

## 7. Scope Boundaries & Non-Fabrication Standards

To maintain rigorous engineering integrity, the hardware validation findings are strictly bounded as follows:

| Metric / Dimension | Verification Status | Notes |
|---|---|---|
| **Bidirectional Translation Functionality** | **VERIFIED (`USER_VERIFIED_HARDWARE_PASS`)** | Explicitly confirmed by owner on two physical Android phones. |
| **Live Captions & TTS Audio** | **VERIFIED (`USER_VERIFIED_HARDWARE_PASS`)** | Both participants observed synchronized captions and speech. |
| **Statistical Latency Benchmarking (p50/p90)** | **SYNTHETIC ONLY (2041.85 ms)** | Synthetic harness benchmarked; human voice latency not mathematically clocked. |
| **Statistical Word Error Rate (WER/BLEU)** | **NOT BENCHMARKED** | Functional intelligibility confirmed; formal linguistic accuracy score not calculated. |
| **Background FCM Doze Mode Wakeup** | **SOFTWARE TESTED** | Android notification handling implemented; physical Doze wakeup not audited across OEMs. |
| **Long-Call Stability (> 15 Minutes)** | **NOT TESTED** | Short-to-medium duration interactive calls tested; multi-hour stress testing pending. |
| **Mode B Regular Number Cellular Dialing** | **PROVIDER BLOCKED** | Exotel SIP v2 entitlement missing; no cellular phone calls placed. |

---

## 8. Automated Test & Code Quality Baseline

Prior to the hardware demonstration, the codebase achieved full automated test passage across all subsystems:

```
Subsystem              Test Framework           Passing Tests       Status
----------------------------------------------------------------------------------
apps/mobile            Flutter Test             139 / 139           PASS (0 lints)
services/backend       Pytest (Unit + DB)        96 / 96            PASS (0 warnings)
services/worker        Pytest (Audio/AI)         31 / 31            PASS (0 warnings)
----------------------------------------------------------------------------------
Total Automated Tests                           266 / 266           ALL PASS
```

- **Flutter Analysis:** `flutter analyze` completed with 0 errors, 0 warnings, and 0 lints.
- **Backend Linting:** `ruff check .` and `ruff format --check .` passed cleanly.
- **Database Migrations:** Alembic revisions `001_initial_schema`, `002_enable_rls`, and `003_dual_call_invitations` verified against live PostgreSQL 17 with Row-Level Security enabled on all tables.
- **Audio Isolation Guard:** Unit and synthetic tests confirm that raw untranslated PCM packets never cross between app and peer/pstn rooms while `mode == "translated"`.

---

## 9. Privacy, Security & Compliance Architecture

TalkBridge is designed around strict privacy-preserving principles:

1. **Zero Cloud Audio / Transcript Storage:**
   - Audio streams are processed ephemerally in volatile memory.
   - No audio files, WAV chunks, or text transcripts are written to disk on the backend or worker.
   - The Supabase database stores only call metadata (session IDs, timestamps, call state, language pair, and participant tokens).
2. **Opt-In On-Device Local Transcripts:**
   - Transcripts can only be saved locally on the user's phone if explicitly enabled in Settings (`saveLocalTranscripts = true`, default is `false`).
   - `AndroidManifest.xml` sets `android:allowBackup="false"` to prevent unencrypted cloud backups of local SQLite databases.
   - Immediate "Clear All History" feature enables one-tap local data deletion.
3. **Cryptographic Token Scoping:**
   - Device tokens use HMAC-SHA256 authentication (`tb_dev.<payload>.<sig>`).
   - LiveKit access tokens are scoped strictly to the user's specific room with a 15-minute time-to-live (TTL) and zero administrator privileges.
   - Push tokens are encrypted at rest in PostgreSQL using AES-CBC (Fernet).
4. **Two-Party Consent Gate:**
   - In Mode A, translation requires mutual activation.
   - In Mode B, an audible Tamil/Telugu disclosure is played to the PSTN callee before translation begins.

---

## 10. Android Artifact & Release Status

The compiled Android application package is documented in [`RELEASE_MANIFEST.md`](RELEASE_MANIFEST.md):

- **Application ID:** `com.talkbridge.prototype`
- **Version:** `1.0.0+1`
- **Release APK Size:** `100,008,350` bytes (~95.37 MB)
- **Release APK SHA-256:** `4481B3B5FD424D37296934366B0778203F9BFF86DFA22F81D6343D8C96159EF9`
- **Debug APK Size:** `233,059,678` bytes (~222.26 MB)
- **Debug APK SHA-256:** `CB5038B9A2B6AEFB4D9A6274FB0ECED6FC7D73463BEB673E9303ED07246400C9`

*Signing Note:* The current release binary was compiled with development signing credentials because production keystore files (`key.jks` and `key.properties`) are excluded from Git for security.

---

## 11. Remaining Production Deployment Requirements

To transition TalkBridge from a verified working prototype to an enterprise production service, the following steps are required:

### 11.1 Permanent Cloud Hosting
- The current demonstration utilized a local FastAPI process surfaced via a temporary Cloudflare tunnel.
- Production deployment requires deploying the containerized backend (`Dockerfile` / `docker-compose.yml`) behind permanent TLS termination (e.g., Google Cloud Run, AWS ECS, Fly.io, or Render).
- `InProcessWorkerCoordinator` currently manages worker subprocesses on the host machine; multi-instance horizontal scaling will require moving worker task dispatch to an external job queue (e.g., Celery / Redis or LiveKit Server SDK agents).

### 11.2 Production Android App Signing
- Generate an official Android release keystore (`keytool`).
- Populate `apps/mobile/android/key.properties` with keystore credentials outside version control.
- Re-run `flutter build apk --release --dart-define=TALKBRIDGE_API_BASE_URL=https://<production-domain>`.

### 11.3 Live Server FCM Push Dispatch
- Configure `FCM_SERVICE_ACCOUNT_JSON` and `FIREBASE_PROJECT_ID` in `services/backend/.env` to enable out-of-band high-priority incoming call wakeups via `FcmHttpV1PushDispatcher`.

---

## 12. External Provider Limitation: Mode B (PSTN Telephony)

The Regular Number Calling feature remains unverified on physical cellular endpoints due to external vendor restrictions:

- **Blocker Classification:** **`PROVIDER_BLOCKED`**
- **Root Cause:** The Exotel telephony account is an unupgraded `Trial` account. Calling the Exotel Trunk API (`/v2/accounts/{sid}/trunks`) returns `HTTP 400 Bad Request` (`Exotel API Version v2 not supported`).
- **Prerequisites for Unblocking:**
  1. Complete Exotel KYC commercial verification and upgrade to an active commercial plan.
  2. Enable Dynamic SIP Trunking v2 on the Exotel account.
  3. Provision LiveKit Cloud Inbound SIP Trunk, Dispatch Rule (`roomPrefix: "tb-call-"`), and Outbound SIP Trunk connected to Exotel's SIP edge.
  4. Verify connectivity using the built-in diagnostic endpoint: `GET /v1/calls/pstn/readiness`.

---

## 13. Quality Roadmap & Future Enhancements

Future iterations beyond the MVP milestone will focus on:
1. **Quantitative Latency Profiling:** Conducting automated audio time-stamping on real mobile hardware to mathematically measure ear-to-ear latency.
2. **Acoustic Noise Resilience:** Evaluating Sarvam Saaras STT accuracy against outdoor Indian street noise and varying accents using the 40-utterance bilingual corpus ([`EVALUATION_CORPUS_40.csv`](EVALUATION_CORPUS_40.csv)).
3. **Multi-Carrier OEM Handover Audits:** Testing seamless WebRTC audio recovery across 4G/5G and Wi-Fi networks on devices from diverse manufacturers (Samsung, Xiaomi, Vivo, OnePlus).
4. **Additional Language Pairs:** Expanding beyond Tamil ↔ Telugu to include Hindi, Kannada, Malayalam, and Bengali.

---

## 14. Official MVP Closure Decision

### Decision Statement
The **TalkBridge Internet Calling MVP (Mode A)** has satisfied all criteria for software readiness and has achieved **owner-confirmed physical hardware validation** across two real Android smartphones with live bidirectional Tamil ↔ Telugu speech translation and synchronized captions.

Therefore, the **Internet Calling MVP milestone is officially CLOSED** with the classification:

# **INTERNET CALLING MVP: USER-VERIFIED WORKING PROTOTYPE**

Mode B (Regular Number Calling) remains fully designed, coded, and unit-tested in the monorepo, and will be validated in a subsequent milestone once Exotel SIP trunking entitlements are provisioned.

---
*Report submitted by Darshini Sankar (`darshini6-ai`) as part of the official TalkBridge repository milestone documentation.*
