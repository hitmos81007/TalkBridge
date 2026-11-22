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
   - Android Gradle Plugin / Flutter Gradle Plugin requested NDK `28.2.13676358`.
   - Installed `ndk/28.2.13676358` via the Android CLI tool.
5. Executed `flutter build apk --debug` inside `apps/mobile/`.
   - Successfully compiled the Android debug APK at:  
     `apps/mobile/build/app/outputs/flutter-apk/app-debug.apk` (Size: ~158 MB).
6. Confirmed application ID remains `com.talkbridge.prototype`.

### Testing Policy Adherence:
- **Physical Android testing is deferred:** No physical handset or emulator was launched.
- **No substitution:** Desktop Windows or Chrome web targets were not used as a substitute for Android testing.
- **Compilation vs Execution distinction:** Clearly recorded that compilation passed, while installation/execution on hardware is PENDING.

### Commands Executed:
- `flutter pub get` -> Got dependencies!
- `flutter analyze` -> No issues found! (ran in 130.2s)
- `flutter test` -> All tests passed! (1 passing test)
- `& "C:\Users\mohit\AppData\Local\Android\Sdk\cmdline-tools\latest\bin\android.exe" sdk install ndk/28.2.13676358` -> Installed NDK 28.2.13676358
- `flutter build apk --debug` -> Built `build\app\outputs\flutter-apk\app-debug.apk` (exit code 0)
- `git status` -> Confirmed working tree clean (build outputs properly ignored).

### Next Planned Task:
- **Task 2.2: Android Permissions and Application Navigation (Hours 8 & 9)**
  - Configure Android permissions (Microphone, Notifications, Network, optional Location).
  - Implement app theme, bottom navigation (Call, History, Settings), screen routing, and state placeholders.
