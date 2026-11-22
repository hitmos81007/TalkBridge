# Document 04 - UI/UX Design Brief

## 1. Design direction

**Aesthetic:** Calm, confident, modern, human, and voice-first. The app should feel like a dependable communication tool, not a technical AI dashboard. Dark mode first for the call screen; high-contrast light surfaces can be used for settings/history if they improve readability.

**Visual metaphor:** Two language bubbles connected by a bridge/waveform. Avoid excessive gradients, neon effects, or clutter.

## 2. Design tokens

| Token | Value | Usage |
|---|---|---|
| Background | `#0B1020` | Main dark background |
| Surface | `#141C2E` | Cards and call panels |
| Raised surface | `#1C2740` | Sheets and selected controls |
| Primary | `#6558E8` | Primary actions / selected language |
| Secondary accent | `#21B89A` | Connected/success/translation-active state |
| Main text | `#F5F7FC` | Headlines and essential information |
| Muted text | `#A7B1C5` | Supporting labels |
| Danger | `#E35D6A` | End/decline actions and errors |
| Warning | `#E9B65C` | Weak connection / low confidence |
| Border | `#29344D` | Dividers and card boundaries |

**Typography:** Inter for Latin UI; Noto Sans Tamil and Noto Sans Telugu (or verified system fallbacks) for native-script content. Use 24-28 sp screen titles, 16-18 sp primary body, 14 sp supporting text, and never make captions smaller than 14 sp on a phone.

**Shape and spacing:** 16-20 dp card radius, 12-16 dp internal spacing, 24 dp page gutters, large 56-64 dp primary call controls. Keep touch targets at least 48 dp.

## 3. App shell

- Bottom navigation: Call, History, Settings.
- Call is the default selected tab.
- During a call, display a dedicated full-screen call surface with persistent hang-up control.
- Use clear status labels and accessible icon + text actions; do not rely on color alone.

## 4. Screen-specific requirements

### Welcome / language setup

- Show TalkBridge wordmark and tagline.
- Explain the product in one short sentence: "Talk in your language. The other person hears theirs."
- Two clearly labelled language selectors: "My language" and "Other person's language".
- Make Tamil and Telugu in both directions the demo pair; do not visually imply all 22 languages are active.
- Show a concise data notice: call audio is processed by cloud speech services when translation is active.

### Home / outgoing call

- Large number field with country code `+91` default.
- Show selected language pair as a persistent compact pill.
- Primary CTA: **Call with translation**.
- Small helper note: "The other person receives a normal phone call and does not need TalkBridge."
- Show the provisioned TalkBridge caller ID note if the provider's number is not the user's personal SIM.

### Incoming call

- Caller label or masked number; never show unsupported identity guesses.
- Language direction is visible.
- Prominent Answer and Decline controls with accessible labels.
- Android CallStyle notification action for background/locked-screen cases where supported.

### Active call

- Top: counterpart label, call duration, connection indicator.
- Middle: two language labels and a subtle animated waveform; use animation only while audio is actually flowing.
- Captions area: each turn shows source language + source text and translated language + translated text. Distinguish incoming and outgoing directions clearly.
- Main control: large **Translate** or **Pause translation** toggle. State must explain whether call is pass-through or interpreted.
- Secondary controls: mute microphone, speaker/earpiece route, share location.
- Bottom: prominent red **End call** button.
- When translation is paused, label it "Normal audio" rather than merely "Off" so the user understands the bridge still works.

### History and transcript

- Display local call records, direction, date/time, language pair and duration.
- Transcript rows show original and translated text with clear direction labels.
- Delete action must be available for each transcript and for all local history.

### Errors and status

- Use plain language: "Connecting to the other phone", "The other person is ringing", "Translation is reconnecting", "Translation paused - the call is still connected".
- Avoid raw error codes.
- Never show "Translated" before translated audio is actually published to the opposite call leg.

## 5. Interaction rules

- Buttons respond immediately with a visible loading/disabled state.
- Do not allow double-tapping Call to create duplicate SIP calls.
- Confirm end-call only if it prevents accidental hang-ups; do not add friction to urgent disconnects.
- Make `Translate` activation a deliberate action; before starting cloud interpretation, show in-app disclosure and play an audible notice to the telephone participant.
- During mode changes, show "Switching language bridge..." and prevent repeated toggles until the worker confirms the new mode.
- Caption updates should not move the call controls unexpectedly; auto-scroll only when the user is already at the bottom.

## 6. Accessibility and reliability

- Support Android system font scaling without clipping.
- High contrast in direct sunlight; minimum 14 sp captions.
- Screen-reader labels for all controls and state announcements.
- Use native Tamil/Telugu scripts, not Roman transliteration by default.
- Provide vibration or sound cues for ringing, connection, and call end, with mute/accessibility settings.
- Respect audio focus and route audio through earpiece, speaker, and Bluetooth headset where supported.
- Keep the call screen resilient to rotate/background/reopen; state comes from backend/LiveKit, not local-only booleans.
