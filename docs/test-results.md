# Test & Verification Results — VoiceFlow AI (Phase 6)

> Honest snapshot of actual executed checks in this environment (Windows, Python 3.12.13 via `uv`, Node v24.13.0, npm 11.3.0; Docker Desktop / PostgreSQL **not running**).

| Check | Status | Actual Result |
| --- | --- | --- |
| Backend static scan (secrets / unsafe calls) | Verified | `0` matches across `backend/app` and `frontend/src` |
| Backend lint (`ruff check .`) | Verified | `All checks passed!` |
| Backend format (`ruff format --check .`) | Verified | `139 files already formatted` |
| Alembic offline SQL (`0001` → `0004`) | Verified | Clean DDL generated with valid constraint names |
| 32-scenario offline AI evaluation (`phase3_eval.py`) | Verified (Simulated) | `intent 32/32`, `category 13/13`, `state 11/11`, `qualification 3/3`, `handoff 32/32`, `unsafe 0` |
| Backend pytest (`uv run pytest`) | Partially Verified | `48 passed, 24 skipped, 1 warning` (24 Postgres integration tests skipped — no `TEST_DATABASE_URL`) |
| Frontend typecheck (`tsc --noEmit`) | Verified | Exit code `0` |
| Frontend unit/component tests (`vitest run`) | Verified | `1 passed (1) · 5 passed (5)` |
| Frontend production build (`vite build`) | Verified | Built `dist/` cleanly (`index.html 0.75 kB`, CSS `19.02 kB`, JS `764.09 kB`) |
| Live PostgreSQL concurrency & worker crash tests | Not Verified | Requires running PostgreSQL 16 (`TEST_DATABASE_URL`) |
| Live Playwright E2E & screenshots (`docs/screenshots/`) | Not Verified | Requires running Docker stack (`postgres` + `backend` + `worker` + `frontend`) |
| Live Twilio / OpenAI / Retell / HubSpot / Google Calendar | Not Verified | Disabled by default; no authorized live credentials provided |

## External Delivery Guarantee Note
VoiceFlow AI guarantees **at most one internal processing job and reply intent** per unique inbound `(provider, MessageSid)` via PostgreSQL unique constraints and atomic `INSERT ... ON CONFLICT DO NOTHING`. External SMS networks remain *at-least-once* — ambiguous provider outcomes are marked `delivery_unknown` for manual review instead of blindly retried.
