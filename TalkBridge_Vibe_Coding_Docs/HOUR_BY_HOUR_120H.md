# TalkBridge - 120-hour hour-by-hour build plan

**Baseline:** 120 focused engineering hours + 20-hour contingency. Six hours per build session. Provider provisioning wait time is outside the engineering-hour estimate.

## Session 1: Hours 1-6

| Hour | Task | Done when |
|---:|---|---|
| 1 | Kickoff: freeze v1 scope, one Android user + one PSTN participant, Tamil and Telugu in both directions, both call directions. | PRD scope and exclusions signed off. |
| 2 | Start Exotel account/KYC/DID/SIP enablement request; confirm this specific user-initiated test-call use case is permitted. | Provider request submitted; blocker and owner recorded. |
| 3 | Create LiveKit Cloud project; inspect Telephony/SIP availability and copy project SIP endpoint/region. | LiveKit project and telephony access verified. |
| 4 | Create Sarvam project/key; smoke-test realtime STT, Tamil/Telugu translation pair, and Bulbul streaming access. | API entitlements and pair test documented; no UI work depends on an untested translation pair. |
| 5 | Install Flutter, Android Studio/SDK, Python, Git, Cursor; run flutter doctor and create a physical-device run target. | Toolchain passes checks; phone/emulator recognized. |
| 6 | Create Git repository and monorepo skeleton; add .env.example, .gitignore, README, branch/commit conventions. | Clean repo; no secrets committed. |

## Session 2: Hours 7-12

| Hour | Task | Done when |
|---:|---|---|
| 7 | Create Flutter Android application and run the default app on the test phone. | TalkBridge app launches on physical Android device. |
| 8 | Add required dependencies and Android permissions for microphone, notifications, network, and optional location. | Permission flow works without requesting unnecessary permissions at startup. |
| 9 | Implement app theme, bottom navigation, screen routing, and reusable loading/error components. | Welcome, Call, History, and Settings screens navigate. |
| 10 | Create FastAPI backend structure, settings validation, logging, and /health endpoint. | Backend starts locally and /health returns healthy. |
| 11 | Create PostgreSQL database and first migrations for devices, preferences, calls, events, and webhooks. | Migrations apply cleanly; schema matches Document 05. |
| 12 | Add lint/test commands, typed request/response models, and local run instructions. | Flutter analyze and Python tests run in CI/local. |

## Session 3: Hours 13-18

| Hour | Task | Done when |
|---:|---|---|
| 13 | Build onboarding and Tamil/Telugu language-pair selection with validation. | Selected language pair persists across app restart. |
| 14 | Build Home/Call screen with +91 default number entry, E.164 validation, and caller-ID note. | Invalid numbers blocked; valid test number formatted correctly. |
| 15 | Build active call screen and explicit call-state view model (ringing/connecting/active/paused/ended). | Call UI state can be driven by a mock state source. |
| 16 | Implement secure local preference storage and demo device registration UI/service. | Preferences persist; device ID is stable but not a hardware fingerprint. |
| 17 | Add Firebase project and FCM token registration endpoint/service (foreground path first). | Backend stores a device push token without exposing service credentials. |
| 18 | Create baseline debug APK and install/update it on the test device. | Baseline APK installs and launches. |

## Session 4: Hours 19-24

| Hour | Task | Done when |
|---:|---|---|
| 19 | Add LiveKit Flutter SDK and public LiveKit URL config; implement room token API on backend. | App can request a short-lived room token. |
| 20 | Implement LiveKit room connect/disconnect from Flutter using server-issued token. | App joins a test LiveKit room. |
| 21 | Publish Android microphone audio and subscribe/play a remote test participant track. | Two LiveKit clients can hear each other in a test room. |
| 22 | Implement audio route, speaker/earpiece toggle, mute, audio focus, and lifecycle callbacks. | Call audio route controls work on target phone. |
| 23 | Add backend token authorization and room/identity scoping; reject arbitrary room names. | User cannot mint a token for another call's room. |
| 24 | Run two-device LiveKit audio smoke test; test disconnect/reconnect and cleanup. | Stable app-leg audio test with logs. |

## Session 5: Hours 25-30

| Hour | Task | Done when |
|---:|---|---|
| 25 | Confirm Exotel KYC, assigned Exophone/DID, SIP trunking entitlement, account credentials, use-case rules, and approved test numbers. | All Exotel blockers resolved or provider fallback decision made. |
| 26 | Create Exotel SIP trunk and credentials; map the approved DID according to Exotel's current SIP guide. | Provider trunk and SIP credentials are configured. |
| 27 | Configure LiveKit inbound SIP trunk using Exotel DID and the provided LiveKit SIP endpoint. | LiveKit accepts an authorized inbound SIP leg. |
| 28 | Create reusable LiveKit inbound dispatch rule for PSTN-side rooms; set ring timeout and metadata requirements. | Inbound call is dispatched to a unique PSTN room. |
| 29 | Configure Exotel/LiveKit outbound trunk using approved edge/auth details; validate destination formatting. | Outbound trunk configuration saved and test destination allowlisted. |
| 30 | Run command-line/console inbound and outbound smoke tests between DID and an ordinary opted-in phone. | A real PSTN participant joins a LiveKit room in both directions. |

## Session 6: Hours 31-36

| Hour | Task | Done when |
|---:|---|---|
| 31 | Implement call-session service and DB state transitions for outgoing/incoming lifecycle. | Session records and status transitions pass tests. |
| 32 | Implement POST /v1/calls/outgoing with E.164 validation, allowlist, rate limit, and idempotency key. | Backend creates a valid outgoing session once. |
| 33 | Generate unpredictable app-room/PSTN-room names and app-side LiveKit token; dispatch worker metadata. | App room token and worker routing metadata returned. |
| 34 | Implement outbound SIP participant creation through LiveKit API in the PSTN room. | Backend can originate a PSTN call without exposing SIP secrets to Flutter. |
| 35 | Implement LiveKit/Exotel webhooks for ringing, answered, participant joined/left, and failed states. | Call status updates from provider events. |
| 36 | Implement timeout, cancel, duplicate-webhook idempotency, end-call and room cleanup paths. | No orphan SIP participant/session after terminal test cases. |

## Session 7: Hours 37-42

| Hour | Task | Done when |
|---:|---|---|
| 37 | Create Python interpreter-worker skeleton and lifecycle; connect it to both private LiveKit rooms for one call ID. | Worker joins app room and PSTN room with scoped identity. |
| 38 | Subscribe to traveller audio in app room; add source-track identification and per-call audio queues. | Worker receives app-side audio frames. |
| 39 | Subscribe to PSTN participant audio in PSTN room; add source-track identification and per-call audio queues. | Worker receives telephone-side audio frames. |
| 40 | Create output audio sources/tracks and publish a test tone/known frame into the PSTN room. | Worker can publish to the PSTN side. |
| 41 | Publish a test tone/known frame into the app room and verify Flutter playback. | Worker can publish to the app side. |
| 42 | Verify room isolation: raw phone/app audio is not directly subscribed by the opposite participant; worker is only bridge. | No untranslated cross-room audio leak in test. |

## Session 8: Hours 43-48

| Hour | Task | Done when |
|---:|---|---|
| 43 | Implement PCM frame conversion, mono downmix, resampling, buffering and timestamps. | Known test audio converts to API-compatible PCM without clipping. |
| 44 | Implement Saaras v4 realtime WebSocket adapter for Android/app-side Tamil (`ta-IN`). | Partial and final Tamil transcript events received. |
| 45 | Implement Saaras v4 realtime WebSocket adapter for PSTN-side Telugu (`te-IN`). | Partial and final Telugu transcript events received. |
| 46 | Feed continuous room audio into the correct STT socket and map transcript events to call/direction. | Both sides produce correctly labelled transcript events. |
| 47 | Configure VAD/endpointing and final-turn flush; tune pause/silence parameters on real voices. | A spoken turn finalizes once without duplicate/early cutoffs. |
| 48 | Add STT socket timeout, reconnect, fatal-error handling, and timing telemetry. | STT errors produce visible safe state, not worker crash. |

## Session 9: Hours 49-54

| Hour | Task | Done when |
|---:|---|---|
| 49 | Implement Mayura translation client with source/target codes, `modern-colloquial`, bounded request, timeout and retry rules. | Backend returns a translated text object. |
| 50 | Test Tamil-to-Telugu on a 20-phrase pickup corpus with native Telugu review. | Pair works or documented fallback decision made. |
| 51 | Test Telugu-to-Tamil on the same pickup corpus with native Tamil review. | Reverse pair works or documented fallback decision made. |
| 52 | Handle transliteration/native script, numerals, locations, names, directions and code-mixed phrases. | Critical entities and numeric text are visible for user confirmation. |
| 53 | Add a safety check for low-confidence/ambiguous landmark, gate, time, and number utterances. | App displays source + translation and prompts repeat/confirm for critical ambiguity. |
| 54 | Send caption/status events to app room via LiveKit data messages without persisting transcript text server-side. | Android receives correctly ordered caption events. |

## Session 10: Hours 55-60

| Hour | Task | Done when |
|---:|---|---|
| 55 | Implement Bulbul v4 Flash TTS WebSocket client with keepalive, configure, text, flush, and completion handling. | Worker receives streamed TTS audio chunks. |
| 56 | Synthesize Telugu target text with `te-IN`; choose and audition a clear Telugu voice. | Telugu speech stream generated for sample phrases. |
| 57 | Synthesize Tamil target text with `ta-IN`; choose and audition a clear Tamil voice. | Tamil speech stream generated for sample phrases. |
| 58 | Decode/resample TTS chunks into LiveKit audio frames; handle telephony codec/sample-rate conversion. | No clipping, speed drift, or format mismatch on test track. |
| 59 | Publish translated Telugu audio to PSTN room and translated Tamil audio to app room; tag output direction. | Generated speech is delivered only to the opposite side. |
| 60 | Run end-to-end worker loop with recorded test sources before live SIP: STT-to-translation-to-TTS in both directions. | Both translation pipelines work with measured timing. |

## Session 11: Hours 61-66

| Hour | Task | Done when |
|---:|---|---|
| 61 | Connect live Android-room audio into STT-to-translation-to-TTS and publish translation into PSTN room. | App-to-phone translation works over live room media. |
| 62 | Connect live PSTN-room audio into STT-to-translation-to-TTS and publish translation into app room. | Phone-to-app translation works over live room media. |
| 63 | Implement worker `PASSTHROUGH` and `TRANSLATED` modes; pass through original PCM only while translation is off. | Normal two-way voice works before translation is activated. |
| 64 | Implement safe switch at turn boundaries; flush stale buffers and stop previous TTS before mode change. | No mixed raw/translated echo during mode switch. |
| 65 | Add interruption/barge-in handling: detect fresh source speech and stop stale translated playback when safe. | Conversation does not continue playing obsolete translated audio. |
| 66 | Instrument end-of-turn, STT final, translation return, first TTS chunk, and playback start; tune buffers. | p50/p90 latency dashboard/log summary available. |

## Session 12: Hours 67-72

| Hour | Task | Done when |
|---:|---|---|
| 67 | Finish outgoing dial UI, destination confirmation, language-pair display and approved-number warning. | Traveller can prepare a real outgoing call. |
| 68 | Connect app call button to backend outgoing endpoint and join app-side room on returned session. | App joins its room while backend starts the PSTN leg. |
| 69 | Create SIP participant via Exotel outbound trunk and attach it to PSTN room; handle ringing/answer. | Ordinary phone rings from the provider-assigned caller ID. |
| 70 | Synchronize call states/timer in Flutter from backend/LiveKit events; add busy/no-answer/error cases. | App UI reflects real call state. |
| 71 | Play audible AI-translation disclosure to PSTN participant; enable interpreted mode only after notice/activation. | Telephone side hears notice before AI processing begins. |
| 72 | Complete outgoing Tamil and Telugu in both directions PSTN call with a live participant; check both directions and hangup cleanup. | One full outgoing real-call acceptance test passes. |

## Session 13: Hours 73-78

| Hour | Task | Done when |
|---:|---|---|
| 73 | Route inbound Exotel DID to LiveKit inbound trunk and PSTN room using reusable dispatch rule. | Incoming call creates a PSTN-side session. |
| 74 | Map called DID/dispatch metadata to the correct registered app device and pending call session. | Backend identifies intended Android user. |
| 75 | Configure FCM high-priority user-visible incoming-call payload and token lifecycle. | Test device receives incoming-call push while app backgrounded. |
| 76 | Implement Android CallStyle incoming notification (native Kotlin bridge or verified Flutter implementation) with Answer/Decline actions. | Call-style notification shows appropriate actions on supported Android version. |
| 77 | Implement accept/decline UI and API; enforce one accepter, invite expiry, and pending-call timeout. | Only one app instance can accept a given inbound call. |
| 78 | Test inbound phone-to-DID-to-LiveKit-to-FCM-to-Android accept path in pass-through mode. | Incoming PSTN call reaches and connects to the Android app. |

## Session 14: Hours 79-84

| Hour | Task | Done when |
|---:|---|---|
| 79 | Implement initial inbound `PASSTHROUGH` audio so answer behaves like a normal two-way call. | User can answer and speak before turning translation on. |
| 80 | Implement one-tap `Translate` activation and transition to `TRANSLATED` after disclosure. | Translation starts mid-call on app-user action. |
| 81 | Implement `Pause translation` to return to pass-through, and resume with disclosure policy as specified. | Original conversation continues when translation is paused. |
| 82 | Complete caller decline, app decline, no-answer timeout, app hangup, caller hangup, and cleanup paths. | No stuck rooms, active billing legs, or stale notifications in tested cases. |
| 83 | Handle FCM foreground/background/terminated states, Android notification permission, locked screen and Doze test. | Known notification behavior/limitations documented per test device. |
| 84 | Test mode changes and translation consent announcement with real PSTN participant; verify no audio bypasses privacy gate. | Consent/mode sequence accepted; audit event is recorded without transcript. |

## Session 15: Hours 85-90

| Hour | Task | Done when |
|---:|---|---|
| 85 | Build caption panel for both directions with original and translated lines and clear speaker labels. | App captions match worker events and order. |
| 86 | Implement local transcript persistence with Drift/sqflite; do not add server transcript storage. | Transcript survives app restart on device. |
| 87 | Implement local recent-call history and transcript detail page. | User can open previous local call transcript. |
| 88 | Implement per-call and all-history deletion; verify deletion removes local rows and indexes. | Delete control works; no server-side transcript copy exists. |
| 89 | Add location permission on demand and generate Google Maps URL from current coordinates. | Correct maps link generated after permission granted. |
| 90 | Add Android share sheet/copy action for Maps link; test denied permission and unavailable location. | Location link can be shared without blocking call. |

## Session 16: Hours 91-96

| Hour | Task | Done when |
|---:|---|---|
| 91 | Test mobile data loss/Wi-Fi switch during live call; implement LiveKit reconnect state handling. | App can reconnect or end gracefully with clear status. |
| 92 | Test Sarvam websocket/API drop; recreate sockets safely and avoid duplicate TTS output. | Worker recovers or clearly pauses translation. |
| 93 | Test duplicate/out-of-order Exotel/LiveKit webhooks and call event races. | Session state remains consistent and events idempotent. |
| 94 | Implement provider/API error messaging, translation-paused fallback, call timeout and max-duration guard. | Every major failure has a safe user-visible outcome. |
| 95 | Apply backend number allowlist, rate limiting, auth ownership checks, and webhook validation. | Demo endpoints reject unauthorized calls and forged events. |
| 96 | Audit secrets, permissions, logging, privacy disclosure and retention; remove audio/text from logs. | Security/privacy checklist passes. |

## Session 17: Hours 97-102

| Hour | Task | Done when |
|---:|---|---|
| 97 | Run five outgoing call scenarios: answer, busy, no answer, caller hangup, traveller hangup. | All outgoing outcomes end in correct state and cleanup. |
| 98 | Run five incoming scenarios: foreground, background, decline, no answer, caller disconnect. | Incoming paths alert/decline/expire correctly. |
| 99 | Run 20 Tamil-to-Telugu and 20 Telugu-to-Tamil scripted utterances; score meaning with fluent reviewers. | Translation score sheet completed; critical phrase failures listed. |
| 100 | Test traffic/noisy environment, fast/slow speech, code-mixed terms and two speakers. | Noise/accent failure cases documented; tune only high-impact issues. |
| 101 | Run 10 pickup-task scenarios and record whether each is completed without third-party help. | Task-completion metric calculated, target 8/10 assessed honestly. |
| 102 | Verify captions, local deletion, location link, call consent and no raw media persistence. | Feature acceptance and privacy checks pass. |

## Session 18: Hours 103-108

| Hour | Task | Done when |
|---:|---|---|
| 103 | Measure end-of-turn to first translated audio for at least 20 utterances and compute p50/p90. | Latency table with environment/network conditions saved. |
| 104 | Inspect STT recognition errors separately from translation errors; fix language/PCM/VAD configuration. | Root causes separated; no blind prompt tweaking. |
| 105 | Tune TTS pace, loudness, codec and buffering; check clipping and intelligibility on phone speaker/earpiece. | Translated speech is audible and understandable in target call setup. |
| 106 | Test incoming call notification on supported Android versions, app background, screen locked, and notification permission off. | Limitations and workarounds documented; supported path stable. |
| 107 | Run poor-network, worker restart, backend restart and room cleanup tests. | Recovery and failure paths verified. |
| 108 | Fix remaining P0/P1 bugs; freeze feature scope after this hour. | No known blocker for the final demo flow. |

## Session 19: Hours 109-114

| Hour | Task | Done when |
|---:|---|---|
| 109 | Polish typography, Tamil/Telugu rendering, call animation, button states and empty/error states. | Consistent, accessible call UI. |
| 110 | Build signed/internal release APK; verify permissions, network security and app version. | Release APK installs on clean target device. |
| 111 | Deploy FastAPI backend and interpreter worker to chosen persistent hosting/LiveKit Cloud agent runtime. | Public backend and worker healthy. |
| 112 | Configure production secrets, database migration, webhook URLs, allowed numbers and observability. | Deployed environment has no development secrets or open test endpoints. |
| 113 | Run live outbound and inbound PSTN smoke tests against deployed environment using two phones. | Deployed call paths both work end-to-end. |
| 114 | Create demo script, test checklist, rollback build, and clearly labelled backup recording if provider/API fails. | Demo is repeatable and fallback does not misrepresent prerecorded audio as live. |

## Session 20: Hours 115-120

| Hour | Task | Done when |
|---:|---|---|
| 115 | Rehearse outgoing Tamil-to-Telugu call from Android to ordinary telephone. | First end-to-end live demo sequence passes. |
| 116 | Rehearse incoming ordinary phone -> TalkBridge DID -> Android answer -> mid-call translation. | Second end-to-end live demo sequence passes. |
| 117 | Verify disclosure notice, pass-through before activation, translation pause/resume and end-call privacy behavior. | Consent and mode-switch flow passes the final run. |
| 118 | Capture app screenshots and short demo video; prepare 2-minute judge narrative and architecture visual. | Presentation assets ready and accurately labelled. |
| 119 | Update README, setup guide, account prerequisites, known limitations, troubleshooting and API references. | Another developer can reproduce the demo from docs. |
| 120 | Tag final Git commit, archive docs/build metadata, verify APK hash and complete final demo checklist. | Prototype release candidate is reproducible and documented. |

## 20-hour contingency reserve

Use only for SIP/provider issues (4h), audio pipeline/latency (4h), Android/FCM background behavior (3h), translation quality (3h), deployment/security/cleanup (3h), and final demo reliability (3h).
