# Document 03 - App Flow: Navigation and User Journey Map

## 1. Navigation model

A simple bottom navigation with **Call**, **History**, and **Settings**. During an active call, the call screen replaces normal navigation and must be reachable from the ongoing-call notification.

## 2. Screens

| Screen | Purpose | Main actions |
|---|---|---|
| Welcome / permissions | Explain TalkBridge and request microphone/notification/location permissions when needed | Continue, permission rationale |
| Language setup | Set traveller language and counterpart language | Select Tamil/Telugu, save pair |
| Home / Call | Start a translated outgoing call or see incoming call | Enter number, Call with translation, recent contacts (demo only) |
| Number confirmation | Confirm destination and disclosure | Confirm call, cancel |
| Incoming call | Show caller label/number and language pair | Answer, decline |
| Active call | Call timer, connection, audio route, translation state | Mute, speaker, Translate/Pause, location, end |
| Captions panel | Show original and translated text for each turn | Expand/collapse, scroll |
| Location share sheet | Generate current Maps link | Share, copy, cancel |
| History | Show locally stored recent calls | Open transcript, delete item |
| Transcript detail | Review source/translated turns | Delete transcript, back |
| Settings | Language pair, privacy notice, permissions, about | Change pair, manage permissions, clear local history |

## 3. First-run journey

1. Open TalkBridge  ->  welcome and purpose explanation.
2. Review cloud-audio processing disclosure.
3. Select traveller language (Tamil) and other-person language (Telugu).
4. Grant microphone permission when the app is ready to place/answer a call.
5. Grant notifications permission for inbound call alerts; explain why it is needed.
6. Optionally grant location permission when user first taps Share location.
7. Register this Android installation/device with backend and obtain a short-lived app session credential.
8. Land on the Call screen.

## 4. Core journey A - outgoing call

1. Home  ->  enter an ordinary telephone number.
2. Validate and display the formatted E.164 destination and the provisioned TalkBridge caller ID note.
3. User taps **Call with translation**.
4. App requests an outgoing call session from FastAPI.
5. App receives a short-lived LiveKit token and joins the app-side room.
6. Backend starts the interpreter worker and originates a SIP call into the PSTN-side room through the configured Exotel trunk.
7. App shows `Calling...`  ->  `Ringing...`  ->  `Connected`.
8. Once the telephone participant answers, play the AI-processing notice. Start in interpreted mode only after the notice/activation condition is satisfied. If caller declines or call fails, show the relevant reason.
9. During the call, user speaks Tamil and receives Telugu; caller speaks Telugu and receives Tamil. App displays both source and translated captions.
10. User can mute their microphone, change speaker/earpiece, pause translation (returns to pass-through), re-enable translation (replay notice if required), share a map link, or hang up.
11. On hang-up, disconnect SIP participant, leave both rooms, stop worker streams, persist local transcript and call metadata, and show call ended.

## 5. Core journey B - incoming call to TalkBridge DID

1. Driver/conductor calls the dedicated TalkBridge DID/Exophone from an ordinary telephone.
2. Exotel sends the call over SIP to LiveKit; LiveKit inbound trunk + dispatch rule places the SIP caller in a PSTN-side room.
3. Backend/worker reads the called DID and finds the associated TalkBridge device.
4. The Android device receives an FCM call invitation. When foregrounded, show the full incoming call screen; in background, show a CallStyle-style incoming notification where supported.
5. If user answers, app joins the app-side room and bridge starts in `PASSTHROUGH` mode, so the call behaves normally.
6. User taps **Translate** when they discover the other person speaks Telugu. The app displays a confirmation/disclosure and the telephone participant hears the AI-processing notice.
7. After the notice, switch to `TRANSLATED` mode at a safe turn boundary.
8. User can pause translation to return to normal pass-through, resume, share location, or end call.
9. If user declines or does not answer within timeout, play a short unavailable message and end the PSTN leg. Do not leave a caller waiting indefinitely.

## 6. Call state model

`idle`  ->  `requesting`  ->  `ringing`  ->  `connecting`  ->  `connected_passthrough`  ->  `disclosure`  ->  `connected_translated`  both directions  `connected_passthrough`  ->  `ending`  ->  `ended`.

Error states: `permission_denied`, `provider_unavailable`, `busy`, `no_answer`, `network_reconnecting`, `translation_unavailable`, `call_failed`, `expired_invitation`.

The app must display state changes from backend/LiveKit events, not infer connection from a button press.

## 7. Important edge cases

- Microphone permission denied: explain how to enable it; do not start a call.
- Notifications disabled: warn that incoming TalkBridge calls may not alert reliably; provide settings shortcut.
- FCM invite arrives after call timeout: ignore and show expired state.
- Two devices receive same invitation: only the first valid accept wins; other attempts show call already answered.
- Caller hangs up before app answers: cancel notification and close pending session.
- App declines: end SIP leg with a polite recorded/streamed message.
- App loses connectivity: show reconnecting; attempt LiveKit reconnection and reattach to session only while SIP caller remains connected.
- Sarvam socket/API fails: show `Translation paused`; return to pass-through only if safe and both parties can understand each other, otherwise clearly announce the limitation and allow hang-up.
- Translation on/off: never mix stale audio; stop old TTS and flush buffers before switching.
- API/worker receives duplicate webhooks: idempotently process each provider event once.
- Number or landmark is uncertain: show caption and prompt the traveller to confirm the critical detail; do not silently guess.
- User ends call: disconnect both legs and delete temporary audio buffers.
- Location permission denied: offer manual share/copy or skip; do not block the call.

## 8. Redirect rules

- Successful first-run setup  ->  Home / Call.
- Incoming FCM tap  ->  Incoming call screen (or active call if already accepted).
- Answer  ->  Active call.
- Decline/timeout  ->  Home with a short status message.
- Hang up  ->  Call summary/history.
- History row  ->  Transcript detail.
- Delete transcript  ->  History, with confirmation and no backend transcript copy to delete.
- Change language pair during active call  ->  disabled; apply only to next call.

## 9. Navigation acceptance criteria

Every screen above is reachable through an obvious path. Back navigation during a live call must not accidentally disconnect it. Hang-up is always available. Loading, empty, error, permission-denied, and reconnecting states are designed before visual polish.
