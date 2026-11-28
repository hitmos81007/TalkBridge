# TalkBridge

> **Speak your language. Be heard in theirs.**  
> Hybrid real-time telephone-call translation system (Tamil `ta-IN` ↔ Telugu `te-IN`).

---

## 1. Overview

TalkBridge enables real-time translated voice conversations between Indian language speakers (supporting colloquial Tamil `ta-IN` ↔ Telugu `te-IN`). The system operates across two calling modes:
- **Mode A — Internet Call (App-to-App):** Two Android smartphone users connect over mobile data or Wi-Fi using short `TB-XXXX-XXXX` invite codes, with bidirectional translated audio and synchronized live captions.
- **Mode B — Regular Number Call (App-to-PSTN):** An Android mobile user connects with an ordinary cellular telephone user over the cellular network. The remote participant requires **no application, no smartphone, and no mobile internet connection**.

### MVP Milestone Status: Verified Working Prototype (Mode A)
- **Result:** **INTERNET CALLING MVP: USER-VERIFIED WORKING PROTOTYPE** (`USER_VERIFIED_HARDWARE_PASS`)
- **Hardware Validation:** Verified by repository owner across two physical Android smartphones communicating via an HTTPS tunnel with live bidirectional Tamil (`ta-IN`) ↔ Telugu (`te-IN`) speech translation, device registration, `TB-XXXX-XXXX` invite codes, and synchronized on-screen captions.
- **Telephony PSTN Mode:** Mode B software is complete and unit-tested, but currently **`PROVIDER_BLOCKED`** pending Exotel commercial Dynamic SIP v2 trunk enablement.
- **Official Closure Report:** See [`docs/release/TALKBRIDGE_MVP_CLOSURE_REPORT.md`](docs/release/TALKBRIDGE_MVP_CLOSURE_REPORT.md).

Key capabilities:
- **Bidirectional Tamil ↔ Telugu translation** for Indian phone calls.
- **Isolated two-room media architecture** ensuring untranslated speech never leaks between participants while translation is active.
- **Audible disclosure & pass-through toggle** respecting participant privacy and legal transparency.
- **Local transcript persistence** with no cloud audio or conversation storage.

---

## 2. Monorepo Structure

```
TalkBridge/
├── apps/
│   └── mobile/                  # Flutter Android application
├── services/
│   ├── backend/                 # FastAPI control plane & database migrations
│   │   ├── app/                 # FastAPI application routes, models & services
│   │   ├── tests/               # Backend unit and integration tests
│   │   └── .env.example         # Template for backend secrets
│   └── worker/                  # Python LiveKit two-room interpreter worker
│       ├── app/                 # Realtime media processing & Sarvam adapters
│       ├── tests/               # Audio pipeline & translation unit tests
│       └── .env.example         # Template for worker secrets
├── shared/
│   ├── schemas/                 # Shared protocols, event models & DTOs
│   └── fixtures/                # 20-phrase audio/text corpora for evaluation
├── scripts/                     # Automation, check & deployment scripts
├── TalkBridge_Vibe_Coding_Docs/ # Source-of-truth planning documentation
├── BUILD_LOG.md                 # Granular engineering build and test logs
├── PROJECT_STATUS.md            # Milestone tracker & blocker registry
├── .gitignore                   # Monorepo secret and artifact exclusion rules
└── README.md                    # This document
```

---

## 3. Technology Stack

- **Mobile Client:** Flutter / Dart (Android targeting physical devices first)
- **Control Plane:** Python (FastAPI, Pydantic, SQLAlchemy/Alembic)
- **Media Engine:** LiveKit Cloud (WebRTC SFU & SIP Telephony Gateway)
- **Telephony Provider:** Exotel SIP Trunk & Exophone Virtual DID
- **Translation Pipeline:** Sarvam AI
  - Realtime Speech-to-Text: `saaras:v4` (WebSocket)
  - Text Translation: `mayura:v1` (Colloquial Dravidian pair)
  - Streaming Speech Synthesis: `bulbul:v4-flash` (WebSocket)
- **Metadata Database:** PostgreSQL (Supabase-managed or local instance)
- **Push Notification:** Firebase Cloud Messaging (FCM High-Priority CallStyle)
- **Local Storage:** SQLite (Drift / sqflite) on Android

---

## 4. Documentation References

Comprehensive system documentation is maintained inside [`TalkBridge_Vibe_Coding_Docs/`](./TalkBridge_Vibe_Coding_Docs/):
1. `docs/01_PRD.md` — Product Requirements Document
2. `docs/02_TRD.md` — Technical Requirements Document
3. `docs/03_APP_FLOW.md` — User Journey & Screen State Machine
4. `docs/04_UI_UX_DESIGN_BRIEF.md` — Design System & Visual Tokens
5. `docs/05_BACKEND_SCHEMA.md` — Relational Schemas & API Contracts
6. `docs/06_IMPLEMENTATION_PLAN.md` — 120-Hour Execution Roadmap
7. `HOUR_BY_HOUR_120H.md` — Quick Milestone Checklist
8. `REFERENCES.md` — Telephony, SDK & API Documentation Links
9. [`docs/release/TALKBRIDGE_MVP_CLOSURE_REPORT.md`](docs/release/TALKBRIDGE_MVP_CLOSURE_REPORT.md) — Official Internet Calling MVP Closure Report (`USER_VERIFIED_HARDWARE_PASS`)

---

## 5. Runtime Configuration Notes (Sprint 7)

- **Mobile API Base URL (`--dart-define`):**
  - Local Android emulator dev default: `http://10.0.2.2:8000`.
  - Staging / production builds require `https://`:
    ```bash
    flutter build apk --debug --dart-define=TALKBRIDGE_API_BASE_URL=https://api.example.com
    ```
  - For trusted local LAN testing over HTTP, pass `--dart-define=TALKBRIDGE_ALLOW_INSECURE_HTTP=true`.
- **Server-Side Push Dispatch (FCM HTTP v1):**
  - `FcmHttpV1PushDispatcher` sends high-priority data-only wakeups when `FCM_SERVICE_ACCOUNT_JSON` (inline JSON or file path) and `FIREBASE_PROJECT_ID` are set in `services/backend/.env`. When unset, dispatch reports `CONFIGURATION_BLOCKED` without blocking call creation.
- **Worker Process Topology Caveat:**
  - `InProcessWorkerCoordinator` spawns and tracks per-call `services/worker` subprocesses in-memory on the backend host. Local and single-instance deployments must run with a single backend process (`--workers 1`); multi-instance cloud scaling requires moving worker orchestration to an external queue/scheduler.
