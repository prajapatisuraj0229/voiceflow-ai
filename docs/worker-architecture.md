# Durable Outbox Worker Architecture (Phase 2)

`backend/app/workers/outbox_worker.py` runs as a dedicated Docker Compose service (`worker`) backed by PostgreSQL `outbox_jobs`.

- **Claiming:** `SELECT ... FOR UPDATE SKIP LOCKED` claims one eligible row (`pending`/`failed` with `next_attempt_at <= now`, or expired `leased` with `lease_expires_at <= now`).
- **Lease fencing:** Each claim generates a fresh UUID `lock_token`. Completion and failure updates include `WHERE id = :id AND lock_token = :token`, preventing a slow/expired worker from overwriting a newer owner's result.
- **Transaction boundaries:** Phase A (short DB read + mark `sending`), Phase B (external provider call with **no** DB transaction held), Phase C (short DB write of final/retry/unknown outcome).
- **Retries & Dead-Letter:** Bounded exponential backoff (`min(base * 2^(attempt-1), 300s)`). Permanent rejections, ambiguous outcomes, and exhausted retries transition to `dead_letter`.
- **Opt-out recheck:** Immediately before sending any queued outbound SMS, the worker re-checks `lead.opted_out` and suppresses delivery if opted out.
- **Graceful shutdown:** Handles `SIGTERM` and `SIGINT`, finishing the active unit of work before exiting and disposing the SQLAlchemy engine.
