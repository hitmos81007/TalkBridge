# TalkBridge — 10 Practical Pickup-Task Evaluation Cases (Hours 103–104)

**Status:** `HARDWARE_PENDING` (Run on two physical Android phones during final Sprint 9 hardware validation; do not fabricate results.)

| Case # | Scenario | Caller (`ta-IN`) Goal | Callee (`te-IN`) Goal | Verification Criteria |
|---:|---|---|---|---|
| 1 | Airport / Station Gate Pickup | Identify exact pillar/exit number | Confirm vehicle color and arrival ETA | Numbers & landmarks preserved; `p90 < 3500ms` |
| 2 | Street Landmark Navigation | Direct left/right turn from known shop | Repeat landmark back to confirm | Left/right & shop name accurately translated |
| 3 | Delay & Reschedule | Communicate 15-minute traffic delay | Acknowledge and propose waiting spot | Time duration (`15` min) preserved accurately |
| 4 | Location Link Handoff | Tap in-call **Location** button & send GPS link | Receive Maps link and confirm pin | Real `lat,lng` Maps link opened; zero persistent location storage |
| 5 | Errand / Medicine Confirmation | Ask if specific item & quantity were bought | Confirm item & price | Item & numeric amount preserved |
| 6 | Low-Signal / Road Noise Check | Speak with street background noise | Request repetition ("Speak slower") | Barge-in cancellation + STT recovery without crash |
| 7 | Mode Switch Mid-Call | Start in `PASSTHROUGH`, switch to `TRANSLATED`, pause back | Hear audible disclosure & confirm consent | Zero raw audio leak during `TRANSLATED` |
| 8 | Incoming Call Wakeup (Screen Off) | Initiate Internet Call from Phone A | Wake Phone B via FCM `CallStyle` & Answer | Answer connects `-peer` room; Decline cancels cleanly |
| 9 | Network Handoff (Wi-Fi → 4G) | Toggle Wi-Fi off mid-call | Observe reconnect banner & resume audio | `Reconnecting audio...` banner clears on recovery |
| 10 | Privacy & History Verification | Enable opt-in transcript save on Phone A; keep off on Phone B | End call & inspect History tab | Phone A saves finalized captions locally; Phone B saves nothing |
