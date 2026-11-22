# TalkBridge Build Log

This document tracks all implementation steps, test executions, commands, and operational decisions chronologically.

---

## Task 1.1: TalkBridge Repository Initialization & Workspace Scaffolding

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
3. Created standalone test runner `scripts/test_sarvam_smoke.py` implementing:
   - Translation tests for direct `mayura:v1` (and `sarvam-translate:v1` / English-pivot fallback if needed).
   - Saaras v4 realtime STT WebSocket test (`wss://api.sarvam.ai/speech-to-text-realtime/ws?language_code=ta-IN&model=saaras:v4`).
   - Bulbul v4 Flash streaming TTS WebSocket test (`wss://api.sarvam.ai/text-to-speech/ws?model=bulbul:v4-flash`).
4. Executed live tests against `api.sarvam.ai` using user's configured `SARVAM_API_KEY` (without exposing or printing credentials).
5. Saved output metrics in `shared/fixtures/sarvam_smoke_results.json` and generated temporary test audio in Git-ignored `audio_buffers/` (`test_smoke_tamil.mp3`: 53KB, `test_smoke_telugu.mp3`: 61KB).

### Key Technical Findings:
1. **Direct Translation Support:**
   - Direct `ta-IN` -> `te-IN` via `mayura:v1` (`modern-colloquial`): **SUPPORTED & PASS** (Avg latency: ~1.47s).
   - Direct `te-IN` -> `ta-IN` via `mayura:v1` (`modern-colloquial`): **SUPPORTED & PASS** (Avg latency: ~1.42s).
   - **No English-pivot required!** A single API call per turn is sufficient, cutting translation latency by 50% compared to a two-step hop.
2. **Saaras v4 Realtime STT WebSocket:**
   - Endpoint: `wss://api.sarvam.ai/speech-to-text-realtime/ws?language_code=ta-IN&model=saaras:v4`
   - Handshake established in 1092.2ms.
   - Received `session.begin` with confirmed server parameters: `encoding: linear16`, `sample_rate: 16000`, `stream_type: balanced`, `turn_detection: vad`.
   - Graceful termination with `session.end` event.
   - Status: PASS for connection/handshake; actual audio transcription marked **PENDING** until a physical voice audio input is fed.
3. **Bulbul v4 Flash Streaming TTS WebSocket:**
   - Endpoint: `wss://api.sarvam.ai/text-to-speech/ws?model=bulbul:v4-flash`
   - Tamil synthesis: 53,498 bytes in 6 chunks; **Time-to-first-chunk (TTFC): 551.2ms**.
   - Telugu synthesis: 61,440 bytes in 7 chunks; **Time-to-first-chunk (TTFC): 564.0ms**.
   - Both audio streams verified non-empty, decoded, and stored in `audio_buffers/`.

### Commands Executed:
- `uv pip install --python services\worker\.venv\Scripts\python.exe requests websockets python-dotenv`
- `& services\worker\.venv\Scripts\python.exe scripts\test_sarvam_smoke.py`
- `git status` -> Confirmed clean state (audio and secrets remain ignored).

### Issues Encountered & Resolved:
- `websockets` library v14+ parameter update: changed `extra_headers` to `additional_headers`.

### Next Planned Task:
- **Task 1.4: Monorepo Checkpoint & Phase 1 Review** (Hours 5 & 6 completion, Git baseline commit).
