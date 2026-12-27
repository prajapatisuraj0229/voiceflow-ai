# Phase 6 Repository & Reliability Audit — VoiceFlow AI

> **Audit date:** 2026-12-27  
> **Scope:** Security, database integrity, concurrency, validation, secrets, dependencies, and test verification across Phases 1–5.

---

## 1. Confirmed Bugs Found & Fixed

| ID | Severity | Component | Summary | Status |
| --- | --- | --- | --- | --- |
| `BUG-01` | P1 — High | `backend/app/services/scheduling_service.py` | `book_appointment()` and `reschedule_appointment()` did not reject past timestamps (`start_utc <= utc_now()`). | **Fixed** (HTTP `400`, `past_appointment_forbidden`) + regression tests added. |
| `BUG-02` | P1 — High | `backend/app/services/lead_service.py` | Ordinary `PATCH /api/v1/leads/{lead_id}` allowed clearing `opted_out` from `true` back to `false` without restriction or audit. | **Fixed** (HTTP `403`, `opt_out_immutable`) + regression test added. |

## 2. Earlier Bugs Already Caught & Fixed in Phases 1–5

- `C-01`–`C-10` (Phase 1): Unrestricted CORS, raw SQL param logging, incomplete PII redaction, import-time `app.listen()`/`process.exit(1)`, conflated liveness/readiness, permissive env validation — resolved in FastAPI rewrite.
- Doubled `ck_` check-constraint prefixes in Alembic `0001_initial_schema.py` — caught via `alembic upgrade head --sql` and fixed.
- Eval assertion mismatch (`11/11` vs `13/13`) in `test_phase3_unit.py` — fixed.
- Unused `React` import (`TS6133`) and missing `vite/client` env typing (`TS2339`) in `frontend/` — fixed.

## 3. Potential Risks & Environment Verification Gaps (NOT Claimed Fixed/Reproduced)

| ID | Severity | Area | Status |
| --- | --- | --- | --- |
| `RISK-01` | P1 (release blocker for prod) | Live PostgreSQL runtime verification | Docker Desktop / PostgreSQL not running in this environment; **24 PostgreSQL integration/concurrency tests** (`test_database_constraints.py`, `test_phase2_postgres.py`, `test_phase3_postgres.py`, `test_phase4_postgres.py`, etc.) are ready to run but were **skipped**. |
| `RISK-02` | P2 | Live external API verification | Twilio, OpenAI, Retell AI, HubSpot, and Google Calendar remain **unverified live** (mock modes active, zero paid credentials provided). |
| `RISK-03` | P2 | npm transitive dependency audit | `npm install` reported `6 vulnerabilities (1 moderate, 3 high, 2 critical)` in the dependency tree; review before production deployment without blind `--force` upgrades. |
| `RISK-04` | P2 | Single-workspace auth model | Current backend uses a single `APP_API_KEY` (`X-API-Key`) for `/api/v1/*`. Sufficient for a single-workspace portfolio prototype; **not** full multi-tenant RBAC. |
| `RISK-05` | P3 | Frontend bundle chunk size | Vite warns the single JS chunk is `764.09 kB` (`gzip 219.52 kB`). Route-based `React.lazy()` code splitting can improve initial load. |

## 4. Secrets & Static Security Scan

- Scanned `backend/app` and `frontend/src` for `dangerouslySetInnerHTML`, `eval(`, `exec(`, `subprocess`, `shell=True`, OpenAI `sk-...` keys, and Twilio `AC...` tokens: **0 matches**.
- `.env` is excluded by `.gitignore`; `.env.example` contains placeholders only.
- Original baseline commit `fa056d3` preserved intact on `archive/ts-prototype-v1` / `legacy-ts-prototype-v1.0.0`.
