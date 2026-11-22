# Document 05 - Backend Schema: Data Model, Security and API Contracts

## 1. Data ownership principles

- Backend database stores device routing, call metadata, consent/mode events and provider webhook idempotency.
- Raw call audio is streamed and discarded; do not save call audio to object storage in v1.
- Full transcripts are saved locally on Android only. The backend may transmit caption events in memory but must not persist transcript text.
- Mobile app never receives provider secrets or database service-role credentials.

## 2. Tables

Types below are PostgreSQL types. Use UUID primary keys and `timestamptz` timestamps. Use migrations committed to Git.

### `app_devices`

| Column | Type | Rules / purpose |
|---|---|---|
| `id` | uuid | PK, generated |
| `installation_id` | text | Unique, random install ID; no hardware fingerprint |
| `phone_e164` | text | Nullable for demo; verified/registered contact phone |
| `assigned_did_e164` | text | DID mapped to this app device for incoming calls |
| `display_name` | text | Optional user-chosen display label |
| `status` | text | `active`, `disabled` |
| `created_at` | timestamptz | Default now |
| `last_seen_at` | timestamptz | Updated on app activity |

### `device_push_tokens`

| Column | Type | Rules / purpose |
|---|---|---|
| `id` | uuid | PK |
| `device_id` | uuid | FK references `app_devices.id`, cascade delete |
| `provider` | text | `fcm` |
| `token_hash` | text | Hash for lookup/audit; raw token stored only if needed for delivery and protected |
| `token_ciphertext` | text | Optional encrypted token for FCM delivery |
| `active` | boolean | Default true |
| `updated_at` | timestamptz | Default now |

### `user_preferences`

| Column | Type | Rules / purpose |
|---|---|---|
| `device_id` | uuid | PK/FK references `app_devices.id` |
| `my_language` | text | `ta-IN` or `te-IN` for v1 |
| `other_language` | text | `ta-IN` or `te-IN`; must differ from `my_language` |
| `region_hint` | text | Optional free-text test preference; no claim of tuned dialect model |
| `updated_at` | timestamptz | Default now |

### `call_sessions`

| Column | Type | Rules / purpose |
|---|---|---|
| `id` | uuid | PK; canonical call ID |
| `device_id` | uuid | FK references `app_devices.id` |
| `direction` | text | `outgoing` or `incoming` |
| `status` | text | `created`, `ringing`, `waiting_for_app`, `connecting`, `active`, `ending`, `ended`, `failed`, `expired` |
| `mode` | text | `passthrough`, `translated` |
| `my_language` | text | Source language of Android user |
| `other_language` | text | Source language of PSTN party |
| `caller_e164` | text | Nullable/masked according to provider privacy setting |
| `callee_e164` | text | E.164 destination or DID |
| `did_e164` | text | DID used by SIP leg |
| `app_room_name` | text | Private LiveKit app-side room |
| `pstn_room_name` | text | Private LiveKit PSTN-side room |
| `sip_participant_identity` | text | SIP participant identity |
| `provider_call_id` | text | Provider call ID, nullable |
| `translation_enabled_at` | timestamptz | Nullable |
| `consent_notice_at` | timestamptz | Nullable |
| `started_at` | timestamptz | Nullable |
| `answered_at` | timestamptz | Nullable |
| `ended_at` | timestamptz | Nullable |
| `end_reason` | text | Sanitized enum/string |
| `created_at` | timestamptz | Default now |

Indexes: `(device_id, created_at DESC)`, `(status, created_at)`, unique partial index on active `provider_call_id` when present, unique `app_room_name`, unique `pstn_room_name`.

### `call_events`

| Column | Type | Rules / purpose |
|---|---|---|
| `id` | uuid | PK |
| `call_id` | uuid | FK references `call_sessions.id`, cascade delete |
| `event_type` | text | `call_created`, `ringing`, `answered`, `mode_changed`, `consent_notice_played`, `worker_error`, `ended`, etc. |
| `metadata` | jsonb | Sanitized technical metadata only; never store transcript/audio/secrets |
| `created_at` | timestamptz | Default now |

### `webhook_events`

| Column | Type | Rules / purpose |
|---|---|---|
| `id` | uuid | PK |
| `provider` | text | `exotel` or `livekit` |
| `external_event_id` | text | Provider event ID / idempotency key |
| `call_id` | uuid | Nullable FK references `call_sessions.id` |
| `payload_hash` | text | SHA-256 of canonical redacted payload |
| `status` | text | `received`, `processed`, `failed`, `ignored` |
| `received_at` | timestamptz | Default now |
| `processed_at` | timestamptz | Nullable |

Unique constraint: `(provider, external_event_id)` where event ID exists. Store no credentials or full unredacted payload.

## 3. Local Android transcript schema

Use Drift/sqflite local DB. Example `local_transcript_turns`:

- `id` (text UUID, PK)
- `call_id` (text; local call ID reference)
- `direction` (text: `app_to_pstn` / `pstn_to_app`)
- `source_language` (text)
- `target_language` (text)
- `source_text` (text)
- `translated_text` (text)
- `created_at` (integer epoch milliseconds)

Store only when transcript saving is enabled. Delete transcript rows and local call index on user request. Backend should not have a transcript sync endpoint in v1.

## 4. Relationships and permissions

- `app_devices` one-to-many `device_push_tokens`.
- `app_devices` one-to-one `user_preferences`.
- `app_devices` one-to-many `call_sessions`.
- `call_sessions` one-to-many `call_events`.
- `call_sessions` one-to-many `webhook_events` (optional association).

Access model:

- Flutter authenticates to FastAPI using a device-scoped short-lived credential. For a private prototype, seed/allowlist demo devices. Production must use stronger phone verification and revocation.
- FastAPI uses server-side database credentials. If Supabase is used, enable RLS on every exposed table and keep service-role credentials only on the backend.
- No public/anon table write access. Mobile must not query tables directly with a service-role secret.
- Validate ownership of `call_id` before issuing room tokens, accepting/rejecting calls, changing mode, or ending a call.
- FCM token is bound to one device installation and can be revoked/rotated.

## 5. API endpoints

| Method + path | Purpose | Key request/response |
|---|---|---|
| `POST /v1/devices/register` | Register installation and FCM token | `installation_id`, optional phone, `fcm_token`; returns device ID + device credential |
| `PUT /v1/preferences` | Save language pair | `my_language`, `other_language` |
| `POST /v1/calls/outgoing` | Start PSTN call | `destination_e164`; returns `call_id`, `status`, app room token/URL |
| `POST /v1/calls/{id}/accept` | Accept incoming DID call | Returns app room token/URL |
| `POST /v1/calls/{id}/decline` | Decline incoming call | Ends SIP leg |
| `POST /v1/calls/{id}/mode` | Set `passthrough` or `translated` | Requires disclosure/notice sequence before translated mode |
| `POST /v1/calls/{id}/end` | End call | Idempotent; disconnect both rooms and SIP participant |
| `POST /v1/webhooks/exotel` | Receive provider events | Verify provider authentication; idempotent |
| `POST /v1/webhooks/livekit` | Receive room/SIP events | Verify webhook signature; idempotent |
| `GET /v1/calls/{id}` | Fetch current call state | Ownership checked |
| `GET /health` | Service health | No secrets in output |

Caption/transcript events travel over LiveKit data messages or a secured ephemeral WebSocket. The backend must not persist caption text.

## 6. Call session and webhook invariants

- One active TalkBridge call per demo device in v1.
- `app_room_name` and `pstn_room_name` are unpredictable and scoped to the call.
- A webhook may arrive more than once; process by unique provider event ID and safe state transition.
- Only the call owner may accept/decline/end/change mode.
- Worker starts translation only when the session state permits and the disclosure notice has been confirmed as played.
- On any terminal state, stop STT/TTS sockets, clear audio buffers, remove workers, disconnect SIP participant, close rooms, and revoke temporary tokens.
- Do not use a guessed or hardcoded phone number as a provider DID.

## 7. Retention and deletion

- Local transcript: retained until user deletes it or clears app data.
- Raw call audio: transient in memory only; never stored by this application in v1.
- Backend call metadata: keep only as long as needed for demo debugging; proposed 30-day cleanup after the prototype test unless the user/admin explicitly deletes earlier.
- Provider/Sarvam processing and operational logs are governed by vendor terms; review them separately and do not claim zero vendor retention without written confirmation.
