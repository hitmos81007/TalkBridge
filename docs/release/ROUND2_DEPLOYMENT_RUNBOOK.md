# TalkBridge Round 2 Cloud Deployment & Distribution Guide

This document defines the deployment runbook for hosting the TalkBridge FastAPI Control Plane and Python AI Interpreter Worker on **Railway**, and distributing the verified Android client via **Firebase App Distribution**.

---

## 1. Architecture Overview

- **FastAPI Control Plane + Worker**: Single container deployed on Railway (`Dockerfile`), running `uvicorn app.main:app` with 1 worker process.
- **Worker Process**: Spawned as isolated subprocesses via `services/worker/` using `InProcessWorkerCoordinator`. Communicates with backend locally.
- **Database**: External Supabase PostgreSQL database (Session store, device registry, invite codes).
- **Media & WebRTC**: LiveKit Cloud (`wss://talkbridge-dev-i76prkau.livekit.cloud`).
- **Voice AI Interpretation**: Sarvam AI API (`saaras:v4` STT, `mayura:v1` translation, `bulbul:v4` TTS).
- **Client**: Flutter Android app (`com.talkbridge.prototype`) pointing to the permanent Railway HTTPS domain.

---

## 2. Railway Deployment Instructions

### Step 1: Create Project on Railway
1. Sign in to [Railway.app](https://railway.app/).
2. Click **New Project** $\rightarrow$ Select **Deploy from GitHub repo**.
3. Choose repository: **`hitmos81007/TalkBridge`**.
4. Select branch: **`deploy/round2-live-link`** (or `main` after PR merge).

### Step 2: Configure Environment Variables in Railway
Under your service **Variables** tab in Railway, set the following protected variables:

| Variable | Value | Notes |
|---|---|---|
| `PORT` | `8000` | (Railway sets this dynamically, Dockerfile supports `${PORT:-8000}`) |
| `ENVIRONMENT` | `production` | Enforces production security settings |
| `DATABASE_URL` | `postgresql://...` | Connection string to your existing Supabase PostgreSQL instance |
| `LIVEKIT_URL` | `wss://talkbridge-dev-i76prkau.livekit.cloud` | Your LiveKit Cloud instance URL |
| `LIVEKIT_API_KEY` | `APIBXbDsTBr5qkL` | LiveKit API Key |
| `LIVEKIT_API_SECRET` | `...` | LiveKit API Secret (from your local backend `.env`) |
| `SARVAM_API_KEY` | `sk_08efu0re_...` | Sarvam AI API Key (from your worker `.env`) |
| `WORKER_SERVICE_DIR` | `/app/services/worker` | Points coordinator to container worker directory |

> [!IMPORTANT]
> Never commit secrets to Git. Enter them directly into the Railway dashboard.

### Step 3: Generate Public Domain
1. In Railway, open service **Settings** $\rightarrow$ **Networking**.
2. Click **Generate Domain** (e.g. `talkbridge-production.up.railway.app`).
3. Verify public health check:
   ```bash
   curl -f https://<YOUR_RAILWAY_DOMAIN>/health
   ```
   Expected response: `{"status":"ok"}`.

---

## 3. Firebase App Distribution Setup

### Step 1: Access Firebase Console
1. Go to [Firebase Console](https://console.firebase.google.com/) for project **`talkbridge-app-9414b`** (or existing TalkBridge project).
2. In the left navigation, select **Release & Monitor** $\rightarrow$ **App Distribution**.
3. If prompted, accept the terms and click **Get started**.

### Step 2: Create Tester Group
1. Click the **Testers & Groups** tab.
2. Click **Add group**, name it `Judges`, and add tester email addresses.

### Step 3: Build & Upload Client APK
Build the release APK injected with the permanent Railway URL:
```bash
cd apps/mobile
flutter build apk --release --no-pub --dart-define=TALKBRIDGE_API_BASE_URL=https://<YOUR_RAILWAY_DOMAIN>
```
The compiled APK will be at:
`apps/mobile/build/app/outputs/flutter-apk/app-release.apk`

Upload `app-release.apk` in the **Releases** tab of Firebase App Distribution, select the `Judges` group, add release notes (e.g., *"TalkBridge Round 2 Verified Tamil-Telugu Internet Calling Pilot"*), and click **Distribute**.

Testers will receive an invite email with a 1-tap download link or can access the app directly via Firebase App Tester.
