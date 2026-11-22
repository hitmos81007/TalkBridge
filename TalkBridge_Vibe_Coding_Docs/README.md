# TalkBridge Vibe-Coding Project Brief

This directory contains six source-of-truth planning documents based on the uploaded guide's six-document framework, plus the standalone 120-hour schedule.

## Files

1. `docs/01_PRD.md` - Product Requirements Document
2. `docs/02_TRD.md` - Technical Requirements Document
3. `docs/03_APP_FLOW.md` - Screen and navigation/user journey map
4. `docs/04_UI_UX_DESIGN_BRIEF.md` - Visual and interaction design guide
5. `docs/05_BACKEND_SCHEMA.md` - Database, APIs, access and retention model
6. `docs/06_IMPLEMENTATION_PLAN.md` - Phases, done criteria and full hour-by-hour sequence
7. `HOUR_BY_HOUR_120H.md` - Standalone hour-by-hour quick reference
8. `REFERENCES.md` - Provider/API documentation links used for the technical plan

## Coding-agent startup prompt

Paste this into Cursor/Claude Code after opening the repository:

> Read all six documents in `/docs` completely before changing code. Treat them as the source of truth. Do not invent a different stack, redesign the call architecture, add out-of-scope features, or expose API secrets in Flutter. Implement only the next unfinished task from Document 06. First inspect the existing repository and report the exact files you plan to change. Keep changes small, preserve passing behavior, add tests, run the relevant checks, and explain how I can verify the task on a physical Android phone. If a vendor API or account capability is uncertain, stop and ask for a smoke test rather than hallucinating an endpoint or claiming it works. After each task, update `BUILD_LOG.md` with the task, files changed, commands run, test result, known issue, and next task. Do not move on while the current phase's done criteria are failing.

## Important project boundaries

- This is a hybrid PSTN/SIP prototype: one TalkBridge Android app user plus one ordinary phone participant.
- The other participant uses an ordinary phone and no TalkBridge installation or mobile data.
- Incoming calls are to the dedicated TalkBridge DID/Exophone, not to an arbitrary personal SIM number.
- Outgoing caller ID is the provider-approved DID/number; do not promise it displays the user's personal number.
- The app does not intercept arbitrary native SIM calls.
- v1 language pair is Tamil (`ta-IN`) and Telugu (`te-IN`) in both directions.
- The voice path is real and bidirectional; this is not a prerecorded or push-to-talk-only demo.
- Translation begins only after an explicit activation and audio disclosure; pause returns to pass-through.
- Local transcript only; no raw audio is saved by the app in v1.
- 120 engineering hours assumes provider accounts/permissions are ready. Reserve up to 20 extra hours; provider KYC/DID provisioning waiting time is not included.

## External access checklist before starting

- [ ] Exotel account KYC completed and DID/Exophone allocated.
- [ ] Exotel confirms SIP trunking and the prototype's user-initiated call use case are permitted.
- [ ] Exotel API credentials and SIP trunk credentials available.
- [ ] LiveKit Cloud project with Telephony/SIP enabled; SIP endpoint/region available.
- [ ] Sarvam API key has realtime Saaras v4 and Bulbul streaming access.
- [ ] Real Tamil and Telugu in both directions Mayura pair smoke test passes; fallback chosen if it does not.
- [ ] Firebase project and Android package configured for FCM.
- [ ] Two Android devices (or one Android plus a PSTN handset) and authorized test phone numbers available.

## Working agreement

The documents are detailed specifications, not proof that third-party services are already provisioned or that model accuracy meets the target. Verify each provider feature and API schema with a live smoke test and current console before coding against it.


## Important provider gate

The PSTN/SIP build depends on Exotel KYC and approved DID/Exophone/SIP access, LiveKit Cloud telephony enablement, and Sarvam realtime speech access. These are external provisioning prerequisites, not coding tasks. If approval or account access is delayed, start Flutter/backend work but do not assume the telephony path is ready.
