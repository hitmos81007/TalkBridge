# Document 02 - TRD: Technical Requirements Document

**Architecture decision:** Flutter Android client + FastAPI control plane + LiveKit Cloud/WebRTC/SIP + Exotel SIP/PSTN + custom Python interpreter worker + Sarvam speech/translation APIs + PostgreSQL metadata + local transcript database.

## 1. System architecture

### Components

- **Flutter Android app:** User interface, microphone/audio device controls, LiveKit client connection, FCM inbound-call notification, captions, local transcript/history, location sharing.
- **FastAPI backend:** Device registration, short-lived LiveKit token issuance, outgoing call creation, incoming-call matching, webhook validation, call lifecycle, push notifications, preferences, and audit-safe events.
- **LiveKit Cloud:** Real-time WebRTC rooms and SIP service. Use two private rooms per call: one app-side room and one PSTN-side room.
- **Exotel SIP trunk:** Indian PSTN connectivity, subject to KYC, DID/Exophone allocation, SIP enablement, commercial availability, and provider approval.
- **Interpreter worker (Python):** Joins both rooms, receives participant audio, runs speech interpretation and sends only translated audio to the opposite room. It also sends captions/status events to the Android side.
- **Sarvam APIs:** Saaras v4 realtime STT WebSocket; Mayura v1 text translation; Bulbul v4 Flash streaming TTS WebSocket.
- **PostgreSQL (Supabase-managed or equivalent):** Device/call/session metadata, routing state, webhook idempotency. Do not use it to store raw call audio or full transcripts in v1.
- **Firebase Cloud Messaging:** Inbound-call alert to the Android device.
- **Local database:** Drift/sqflite on Android for transcript history and user-controlled deletion.

## 2. Critical media architecture

Use two isolated LiveKit rooms per call:

- `tb-{call_id}-app`: Android traveller and interpreter worker.
- `tb-{call_id}-pstn`: SIP phone participant and interpreter worker.

The interpreter worker is the only bridge between the rooms. It subscribes to the traveller's original audio in the app room and publishes the translated Telugu track into the PSTN room. It subscribes to the telephone participant's original audio in the PSTN room and publishes the translated Tamil track into the app room. Do not put the traveller and PSTN participant in the same room: that reduces the risk of exposing untranslated audio to the opposite participant and makes routing explicit.

The worker has two session modes:

- `PASSTHROUGH`: forward original audio between rooms with minimal processing. This is the default for incoming calls after the app answers; it allows the conversation to remain normal before the user activates translation.
- `TRANSLATED`: stop forwarding raw source audio and instead send generated translated audio to the opposite room. Activate only after the app user chooses translation and the telephone participant hears the consent/AI-processing notice.

During a mode change, switch at a safe turn boundary, flush pending speech buffers, stop stale TTS playback, and prevent self-audio/echo loops.

## 3. Call flows

### Outgoing

1. User enters a destination in E.164 format and chooses `Call with translation`.
2. App calls FastAPI `POST /v1/calls/outgoing` using its device credential.
3. Backend validates the destination against demo allowlist/rate limits and provider policy, creates `call_sessions`, `app_room`, and `pstn_room` names, and starts/dispatches the interpreter worker.
4. Backend returns a short-lived LiveKit token for the app room; app joins and publishes its mic.
5. Backend uses the configured LiveKit outbound SIP trunk to create a SIP participant in the PSTN room (Exotel is the PSTN leg).
6. When the PSTN participant answers, play a short disclosure notice to that participant. Once the notice has completed, enter `TRANSLATED` mode if the app user selected it; otherwise remain in pass-through.
7. Worker runs both audio directions. App receives captions/status events. End action disconnects SIP participant, both rooms, and worker; persist metadata only.

### Incoming

1. A caller dials the dedicated TalkBridge DID/Exophone.
2. Exotel routes the DID through the SIP trunk to LiveKit. The inbound trunk and dispatch rule create/join the PSTN-side room.
3. Backend/worker identifies the called DID and maps it to the registered Android device. The worker plays a short waiting/ringback prompt and applies an accept timeout.
4. Backend sends a high-priority FCM user-visible notification with call ID, caller label/number if permitted, and expiry.
5. The app displays an incoming-call screen/Android CallStyle notification. User accepts or declines.
6. On accept, app joins the app-side room. Worker connects the audio paths in `PASSTHROUGH` mode first. User may tap `Translate` during the call.
7. Before switching to `TRANSLATED`, play an audible disclosure to the PSTN participant. If declined or timed out, terminate cleanly.

**Boundary:** This is a call to a dedicated TalkBridge number, not interception of an arbitrary call to the user's personal SIM number. Direct personal-SIM call interception is not part of this prototype.

## 4. Technology choices

| Layer | Choice | Notes |
|---|---|---|
| Android UI | Flutter / Dart | Use current stable Flutter; target Android physical devices first. |
| Live media client | `livekit_client` Flutter package | LiveKit room connection, microphone, audio output, data events. |
| Backend | Python 3.11+ / FastAPI | REST, webhooks, tokens, orchestration. |
| Media worker | Python LiveKit RTC/Agents worker | Custom two-room bridge; not a generic AI chatbot. |
| Telephony | LiveKit Cloud SIP + Exotel SIP trunk | Official Exotel guide documents both inbound and outbound paths. |
| Speech recognition | Sarvam `saaras:v4` realtime WebSocket | Fixed language per side: `ta-IN` or `te-IN`; mono 8/16 kHz input as required by API. |
| Translation | Sarvam `mayura:v1` | First candidate for colloquial Tamil and Telugu in both directions; verify the direct pair with live API smoke tests before committing. If quality or pair availability fails, evaluate `sarvam-translate:v1` as formal-style fallback. |
| Speech generation | Sarvam `bulbul:v4-flash` WebSocket | Tamil `ta-IN`, Telugu `te-IN`; stream chunks, convert to media frames. |
| Device push | Firebase Cloud Messaging | Incoming DID call alerts. |
| Incoming-call notification | Android `Notification.CallStyle` via a thin Kotlin bridge or vetted Flutter plugin | Answer/decline actions; test Android versions and permissions. |
| Metadata DB | PostgreSQL, managed through Supabase or equivalent | Backend only. No client-side service-role access. |
| Local transcripts | Drift/sqflite | Store captions locally; delete on user request. |
| Hosting | LiveKit Cloud for rooms/SIP/worker deployment; Render/Fly.io/Cloud Run for FastAPI | Choose one persistent backend host; websocket/media worker must not be deployed as a short-lived serverless function. |
| Version control | Git + GitHub | Small commits at each milestone. |

## 5. Sarvam integration details and caveats

- Saaras v4 realtime STT accepts WebSocket audio input and emits partial/final transcript events; configure the appropriate source `language_code`, `stream_type`, endpointing/VAD, audio encoding and sample rate. Use the current realtime API rather than an old REST-only recording flow.
- Mayura v1 supports Tamil (`ta-IN`) and Telugu (`te-IN`) among its language codes and supports colloquial modes. Its published language page clearly lists English both directions Indian language support; the direct Tamil and Telugu in both directions pair must be proven with a real request. If the pair is rejected or quality is not acceptable, test Sarvam-Translate v1 (formal mode) or another approved model before building more UI around it.
- Bulbul v4 Flash streaming TTS supports Tamil and Telugu and returns streaming audio chunks over WebSocket. Configure output codec/sample rate explicitly. Decode/resample to the audio format accepted by the LiveKit audio source and SIP leg.
- Keep Sarvam keys server-side. Never place provider keys in Flutter assets, source, logs, or the APK.
- The published LiveKit Sarvam STT plugin documentation describes a realtime path using a legacy `saaras:v3-realtime` model; this project should use a custom adapter to the current `saaras:v4` realtime WebSocket unless the LiveKit plugin is verified to support the required model/version.

## 6. Audio processing pipeline

For each direction independently:

1. Receive the LiveKit audio frames from the source room.
2. Convert/downmix/resample to mono PCM accepted by Saaras realtime (confirm 8 kHz/16 kHz and encoding settings for the stream).
3. Stream frames to Saaras v4. Display partial transcript events on the Android side; wait for final utterance/endpoint event before translation.
4. Send final source text and source/target language codes to Mayura. Use colloquial mode only after pair smoke test confirms it works.
5. Convert returned native-script target text with Bulbul v4 Flash streaming TTS.
6. Decode audio chunks and resample/pack them into LiveKit audio frames suitable for publication; handle the negotiated SIP codec on the PSTN leg.
7. Publish only to the opposite room. Send caption metadata to the app room over LiveKit data messages.
8. Record timestamps for speech-end, STT-final, translation response, first TTS chunk, and playback start. Never log raw audio or transcript content by default.

## 7. Environment variables (names only)

Backend/worker secrets:

- `LIVEKIT_URL`
- `LIVEKIT_API_KEY`
- `LIVEKIT_API_SECRET`
- `LIVEKIT_SIP_INBOUND_TRUNK_ID`
- `LIVEKIT_SIP_OUTBOUND_TRUNK_ID`
- `EXOTEL_ACCOUNT_SID`
- `EXOTEL_API_KEY`
- `EXOTEL_API_TOKEN`
- `EXOTEL_SIP_USERNAME`
- `EXOTEL_SIP_PASSWORD`
- `EXOTEL_DID_E164`
- `SARVAM_API_KEY`
- `DATABASE_URL`
- `FCM_SERVICE_ACCOUNT_JSON` (or workload identity file path)
- `APP_BASE_URL`
- `INBOUND_RING_TIMEOUT_SECONDS`
- `DEMO_ALLOWED_DESTINATIONS`
- `LOG_LEVEL`

Flutter public configuration (no secrets):

- `API_BASE_URL`
- `LIVEKIT_URL` (public endpoint only)
- `FIREBASE_PROJECT_ID` (Firebase client config)
- `APP_ENV`

## 8. Security, consent and privacy requirements

- Backend issues short-lived, room-scoped LiveKit tokens. Never expose LiveKit API secret, Exotel credentials, Sarvam API key, database service-role key, or FCM service credential to Flutter.
- Validate Exotel/LiveKit webhooks, verify signatures/authentication per current provider docs, and process events idempotently.
- Restrict demo outbound calls to approved test numbers; apply rate limits and maximum call duration.
- Tell the app user that call audio is sent to cloud speech/translation services. Before translation begins, play a concise notice to the PSTN participant. Add a pause/stop-translation control.
- Do not save raw audio. Store full transcripts only in app-local storage and make deletion available. Backend logs should contain call IDs and technical timing/error metadata only.
- Apply database least privilege and RLS if using Supabase. The mobile app must never use a database service-role key.
- Use HTTPS/WSS; store device refresh credentials securely (Android Keystore through an appropriate secure-storage package).
- Obtain provider approval for this call-routing use case. Do not use the prototype for unsolicited, promotional, or bulk calling.

## 9. External account prerequisites / schedule risk

Before the 120-hour implementation clock begins, confirm: Exotel account KYC, DID/Exophone allocation, SIP trunking access and credentials; LiveKit Cloud project with Telephony enabled and SIP endpoint; Sarvam key with realtime STT and streaming TTS access; Firebase project; test Android device; test PSTN number. Exotel's onboarding guidance states KYC is required for virtual-number allocation; its SIP quickstart lists KYC, API credentials and an Exophone as prerequisites. Approval/provisioning wait time is external calendar time and is not included in the 120 engineering hours. If Exotel cannot approve the use case or provide the required SIP path, pause telephony-specific coding and evaluate another permitted SIP provider.
