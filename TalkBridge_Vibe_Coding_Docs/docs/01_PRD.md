# Document 01 - PRD: Product Requirements Document

**Product:** TalkBridge  
**Tagline:** Speak your language. Be heard in theirs.  
**Version:** 1.0 - Android hybrid telephony prototype  
**Status:** Build brief / source of truth  
**Primary language pair for demo:** Tamil (`ta-IN`) and Telugu (`te-IN`) in both directions  
**Build estimate:** 120 focused engineering hours + 20-hour contingency

## 1. Product summary

TalkBridge is an Android application that lets a traveller have a live interpreted telephone conversation with a person using an ordinary mobile or landline phone. The traveller uses the TalkBridge Android app. The other participant calls or receives a call through a provisioned TalkBridge/telephony number and does not install TalkBridge or need mobile data. A cloud telephony bridge connects the phone network to a real-time media session. A translation worker processes each participant's speech and plays translated speech to the other participant.

This prototype must demonstrate a genuine PSTN call with bidirectional voice interpretation, not a prerecorded demo, voice-message exchange, or two-app-only video-call simulation.

## 2. Problem

People who travel or move between Indian states can book transport digitally but still struggle when a driver, conductor, employer, hostel worker, or customer calls them in a language they do not understand. The hardest moment is often a live voice conversation in a noisy or unfamiliar setting. Typing, switching apps, or asking a stranger to translate creates friction and dependence.

## 3. Target users

**Primary user:** A traveller, student, migrant worker, or gig worker using an Android phone who can speak one supported language but needs to communicate by phone with someone speaking another. For this prototype, the supported pair is Tamil and Telugu.

**Other participant:** A driver, conductor, local contact, or service provider using an ordinary telephone. They should not need an app, account, smartphone, or internet connection.

## 4. Core value proposition

A user can call or receive a call through TalkBridge, activate interpretation when needed, and conduct a two-way conversation in their own language while the other person hears theirs. The other party's device and habits remain unchanged.

## 5. Must-have features for this prototype

1. Android onboarding with preferred language and counterpart language (Tamil/Telugu for v1).
2. Outgoing call from the app to an entered E.164 phone number through the cloud SIP/PSTN bridge.
3. Incoming call to a dedicated TalkBridge DID/Exophone, routed to the registered Android device.
4. Inbound-call alert in the Android app using Firebase Cloud Messaging (FCM); user can accept or decline.
5. A real telephone participant on one side and the Android LiveKit participant on the other.
6. Bidirectional speech interpretation: Tamil audio  ->  Tamil transcript  ->  Telugu translation  ->  Telugu speech; reverse the pipeline for Telugu.
7. A live call screen with call state, timer, mute, speaker, translation on/off, and hang-up controls.
8. Translation can be enabled or paused during a connected call. When paused, the bridge returns to normal audio pass-through; it must not silently mute both participants.
9. A clear, user-controlled activation step and an audible notice to the telephone participant before their audio is sent for AI interpretation.
10. Original and translated captions visible on the Android device. The ordinary phone participant hears the translated voice; they do not receive an app caption screen.
11. A local transcript/history stored on the Android device, with delete controls. Do not persist raw call audio in the prototype.
12. One-tap location-link creation and Android share-sheet handoff (for example, sending a Maps link through the user's messaging app).
13. Useful call states and errors: ringing, connecting, waiting for answer, active, interpreting, paused/pass-through, reconnecting, failed, ended.
14. Basic operational logs and latency measurements without logging raw audio, API secrets, or transcript content.

## 6. Nice-to-have (only after must-haves pass)

- Regional speech preference selector for test metadata (not a claim of a dialect-tuned model).
- A small library of verified pickup phrases for human evaluation.
- A call quality panel showing measured delay and connection status.
- Optional noise suppression if the baseline telephony and AI pipeline is stable.
- A second language pair only after Tamil and Telugu in both directions is validated.

## 7. Out of scope for v1

- Intercepting, modifying, or translating an arbitrary call made directly to the user's normal SIM number in the native dialer.
- Claiming the app can join any cellular call after the user answers it.
- Full-duplex simultaneous overlapping speech interpretation; v1 uses turn detection and natural one-speaker-at-a-time turn-taking.
- All 22 scheduled languages, every dialect, voice cloning, or guaranteed translation accuracy.
- True offline/on-device speech recognition, translation, or text-to-speech.
- iOS, a public app-store launch, production-grade multi-region scaling, call recording, analytics dashboards, payment plans, or enterprise administration.
- Guaranteed display of the user's personal SIM number as caller ID. Outgoing caller ID depends on the approved telephony provider configuration and number allocation.

## 8. Core user stories

- As a traveller, I want to save Tamil as my language and Telugu as the other language so that I do not configure the pair during a stressful call.
- As a traveller, I want to call a driver's ordinary phone number from TalkBridge so that the driver does not need an app.
- As a traveller, I want the other person to hear translated speech rather than a text message so that the call remains a voice conversation.
- As a traveller, I want to receive a call made to my TalkBridge number so that a driver can contact me first.
- As a traveller, I want to answer first and activate translation with one tap so that ordinary conversation can remain untranslated until needed.
- As a telephone participant, I want to use my regular phone without installing anything or using mobile data.
- As a user, I want to see translated text and delete my transcript so that I can review or remove my local history.
- As a traveller, I want to share a map link quickly so that the other person can find the pickup location.

## 9. Success metrics and acceptance targets

These are prototype targets, not achieved results or guaranteed model performance.

- **Call routing:** At least 4/5 successful outgoing test calls connect the Android app to an ordinary telephone participant; at least 4/5 incoming DID tests alert the correct app device.
- **Translation:** At least 16/20 scripted utterances in each direction are judged meaning-preserving by a fluent human reviewer. Critical location, gate, landmark, time, and number information receives special review.
- **Task outcome:** Target 8/10 scripted pickup tasks completed without a third person taking either phone.
- **Latency:** Measure end-of-speaker-turn to first translated audio. Initial target: median at most 5 seconds and p90 at most 8 seconds on the test network; report actual measured values.
- **Routing correctness:** 100% of test utterances are delivered only to the opposite participant, never played back to their own speaker.
- **Privacy:** No raw audio or full transcript content stored on the backend by default; transcript deletion removes the local record.

## 10. Demo narrative

A traveller in Hyderabad receives or places a call with a Telugu-speaking bus conductor while the traveller's language is set to Tamil. The traveller answers/starts the call, activates TalkBridge, hears a short translation notice, and speaks Tamil. The conductor hears Telugu. The conductor replies in Telugu and the traveller hears Tamil and sees captions. The traveller shares a location link, confirms the pickup point, and ends the call. Demonstrate both outgoing and incoming DID flows if the provider setup allows both.

## 11. Product constraints and assumptions

- Android only; one app user and one PSTN participant per call.
- One dedicated Exotel DID/Exophone or an alternative approved Indian SIP DID is available.
- Exotel KYC, DID allocation, SIP permissions, LiveKit Cloud telephony, and Sarvam real-time API access are approved before the critical integration window.
- The caller/recipient uses a test number they own or have permission to call. Provider rules and calling restrictions must be checked before real calls.
- Internet is required on the Android device and cloud bridge. The PSTN participant only needs ordinary telephone service.
- Audio is processed by cloud services. The UI must disclose this before interpretation begins and the telephone side must hear a brief notice.

## 12. Definition of done

A release APK on a physical Android phone can place a real PSTN call through the configured provider, receive a real inbound call through the dedicated DID, switch between pass-through and interpreted mode, translate Tamil and Telugu in both directions voice in both directions, show app-side captions, store/delete a local transcript, share a map link, and end/clean up both call legs reliably. Known limitations are documented honestly.
