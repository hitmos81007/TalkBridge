# TalkBridge — Sprint 9 Release, Deployment & Demo Package

## 1. Architecture Summary
TalkBridge preserves **two real calling modes** inside one Flutter Android application (`com.talkbridge.prototype`):
- **Mode A — Internet Call (`call_type="internet"`):** Two Android phones connect via separate LiveKit rooms (`tb-call-{id}-app` and `tb-call-{id}-peer`) bridged by an isolated Python `BidirectionalInterpreterWorker` running Sarvam Saaras v4 STT → Mayura v1 Translate → Bulbul v4 Flash TTS (`ta-IN ↔ te-IN`).
- **Mode B — Regular Number Call (`call_type="regular_number"`):** One Android user (`-app` room) communicates with an ordinary cellular telephone (`-pstn` room) via Exotel/LiveKit SIP. Audible Tamil/Telugu disclosure (`POST /control/pstn-consent`) and verified consent (`POST /control/pstn-consent-confirm` / `/v1/calls/{id}/pstn-consent-confirm`) are required before `TRANSLATED` mode activates.

## 2. Backend & Worker Deployment Guide (Docker / HTTPS)
1. Configure `services/backend/.env` and `services/worker/.env` (never commit `.env` files).
2. Validate and run locally with Docker Compose:
   ```powershell
   docker compose config
   docker compose build
   docker compose up -d
   curl.exe http://127.0.0.1:8000/health
   docker compose down
   ```
3. **Production HTTPS hosting:** Deploy behind TLS termination (e.g., Cloud Run, Fly.io, Render, or Nginx + Let's Encrypt) with `--workers 1` (required by `InProcessWorkerCoordinator`), `ENVIRONMENT=production`, `APP_BASE_URL=https://<your-domain>`, and internal worker control ports never exposed publicly.

## 3. Android APK Installation & Release Signing Guide
- **Debug APK:** `apps/mobile/build/app/outputs/flutter-apk/app-debug.apk`
- **Release APK:** `apps/mobile/build/app/outputs/flutter-apk/app-release.apk`
- **Production Release Signing (Outside Git):**
  1. Generate keystore: `keytool -genkey -v -keystore apps/mobile/android/key.jks -keyalg RSA -keysize 2048 -validity 10000 -alias talkbridge`
  2. Create `apps/mobile/android/key.properties` (`.gitignore`d):
     ```properties
     storePassword=<your-store-password>
     keyPassword=<your-key-password>
     keyAlias=talkbridge
     storeFile=../key.jks
     ```
  3. Build with production HTTPS API URL:
     ```powershell
     cd apps/mobile
     flutter build apk --release --dart-define=TALKBRIDGE_API_BASE_URL=https://<your-domain>
     ```

## 4. Environment Variable Checklist
- `DATABASE_URL` (Supabase PostgreSQL + RLS migrations `001`–`003`)
- `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`
- `SARVAM_API_KEY`
- `DEVICE_AUTH_SECRET`, `WORKER_AUTH_SECRET`, `PUSH_TOKEN_ENCRYPTION_KEY`
- `APP_BASE_URL` (public HTTPS URL for webhooks)
- `FCM_SERVICE_ACCOUNT_JSON` (path or JSON for `FcmHttpV1PushDispatcher`)
- `EXOTEL_ACCOUNT_SID`, `EXOTEL_API_KEY`, `EXOTEL_API_TOKEN`, `EXOTEL_DID_E164`, `LIVEKIT_SIP_INBOUND_TRUNK_ID`, `LIVEKIT_SIP_OUTBOUND_TRUNK_ID` (when Exotel SIP v2 is enabled)

## 5. Two-Minute Live Demo Script
1. **0:00–0:25:** Show both phones on `CallHomeScreen` (`Regular Number` + `Internet Call` tabs) and `Settings` (`ta-IN ↔ te-IN`, `Save call transcripts locally` off by default).
2. **0:25–0:55:** Initiate Mode A Internet Call via `TB-XXXX-XXXX` invite code -> show incoming `CallStyle` notification / banner on Phone B -> Accept -> show Passthrough audio.
3. **0:55–1:30:** Tap **Start Translation** -> confirm two-party AI consent -> speak Tamil on Phone A & Telugu on Phone B -> show live `tb.captions` panel & translated TTS audio.
4. **1:30–2:00:** Tap **Location** (show real GPS coordinates without persistent storage) -> **Pause Translation** -> **End Call** -> show honest Regular Number diagnostic status (`GET /v1/calls/pstn/readiness`).

## 6. Two-Phone Hardware & Notification Checklist (`HARDWARE_PENDING`)
- [ ] `adb devices` shows 2 physical Android phones.
- [ ] Install release/debug APK via `adb install -r ...`.
- [ ] Test Mode A outgoing + incoming FCM `CallStyle` Answer/Decline from foreground, background, and locked screen (verify lock-screen privacy hides caller number).
- [ ] Run 40-utterance corpus ([EVALUATION_CORPUS_40.csv](EVALUATION_CORPUS_40.csv)) and 10 pickup tasks ([PICKUP_TASK_EVALUATION.md](PICKUP_TASK_EVALUATION.md)).
- [ ] Verify Wi-Fi -> 4G network handoff (`Reconnecting audio...` banner).

## 7. Exotel Provider Blocker Guide (`PROVIDER_BLOCKED`)
- Exotel Trial account currently returns `HTTP 400` on `/v2/accounts/{sid}/trunks`.
- Upgrade Exotel KYC/plan, enable **Dynamic SIP Trunking v2**, obtain SIP edge host/port/credentials & DID, create LiveKit Inbound SIP Trunk + `SIPDispatchRuleIndividual` (`roomPrefix: "tb-call-"`) + Outbound SIP Trunk, and verify via `GET /v1/calls/pstn/readiness`.

## 8. Troubleshooting, Known Limitations & Rollback
- **SQLite Encryption:** Local SQLite transcripts (`sqflite`) are unencrypted at rest on-device; mitigated via opt-in default `false`, `android:allowBackup="false"`, and instant History clear-all deletion.
- **Docker Runtime:** `docker compose` static config validated (`exit 0`); local daemon runtime build/up pending Docker Desktop start.
- **Rollback:** Revert to any verified commit (`git checkout <sha>`) or disable `TRANSLATED` mode / PSTN routing via env flags without schema changes.
