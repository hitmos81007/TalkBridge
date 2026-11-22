# TalkBridge

> **Speak your language. Be heard in theirs.**  
> Hybrid real-time telephone-call translation system (Tamil `ta-IN` ↔ Telugu `te-IN`).

---

## 1. Overview

TalkBridge enables an Android mobile user to engage in a seamless, real-time translated voice conversation with an ordinary cellular telephone user. The remote participant requires **no application, no smartphone, and no mobile internet connection**.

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
