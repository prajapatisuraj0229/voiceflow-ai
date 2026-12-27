# Idempotency & Deduplication Architecture (Phase 2)

## 1. Concurrent Inbound SMS Deduplication

`TelephonyService.ingest_inbound_sms()` handles simultaneous deliveries of the same `MessageSid` using PostgreSQL atomic unique constraints inside a single transaction (no check-then-insert races, no in-memory sets):

1. `INSERT INTO webhook_events (...) VALUES (...) ON CONFLICT ON CONSTRAINT uq_webhook_events_provider_event_id DO NOTHING RETURNING id`.
2. Concurrent requests serialize on the unique index `(provider, external_event_id)`.
   - **Exactly one** transaction receives an `id`. It creates (or retrieves) the `Lead` and `Conversation`, records any `STOP` opt-out, inserts the `Message` (`ON CONFLICT DO NOTHING`), inserts **one** `OutboxJob` with `deduplication_key = "sms.process_inbound:<provider>:<MessageSid>"`, and commits.
   - **All duplicate** transactions receive `None`, atomically increment `webhook_events.duplicate_count` and update `last_duplicate_at`, commit, and return an empty TwiML acknowledgement.
3. No slow external calls or LLM requests occur inside the inbound webhook transaction.

## 2. Reply Delivery Strategy

VoiceFlow AI uses **one** reply strategy: inbound webhooks return an **empty** `<Response/>` TwiML acknowledgement promptly, and the durable PostgreSQL worker generates and queues the outbound reply via `OutboxJob`.

## 3. Scoped Client Idempotency Keys

`POST /api/v1/calls/outbound` and `POST /api/v1/messages/send` accept an optional `idempotency_key` scoped by `(scope, caller_id, idempotency_key)` in `idempotency_records`. A SHA-256 hash of the canonical request payload rejects mismatched reuse with `409 Conflict`.

## 4. Callback Requests & Status Events

- `callback_requests`: `UNIQUE(source_call_id)` prevents duplicate callback requests on IVR webhook retries.
- `provider_status_events`: `UNIQUE(provider, entity_type, event_fingerprint)` preserves distinct lifecycle events per call/message while deduplicating exact replays. Terminal states (`completed`, `failed`, `delivered`, `undelivered`, etc.) are immutable.

## 5. Delivery Guarantees (Honest Distinction)

- **Exactly one internal processing job** per unique `(provider, MessageSid)` — guaranteed by PostgreSQL unique constraints.
- **Idempotent application processing** — worker reply creation uses deterministic job key `sms.send_outbound:rule_reply:<inbound_message_id>`.
- **Physical SMS delivery** — external SMS networks provide *at-least-once* semantics, never mathematical *exactly-once*. On ambiguous timeouts (`AmbiguousProviderOutcomeError`), VoiceFlow AI marks the message `delivery_unknown` and requires manual review instead of blindly retrying.
