# Bug & Fix Register — VoiceFlow AI (Phase 6)

> Every entry below reflects an **actual** defect discovered in this repository. Hypothetical risks are listed separately in `docs/phase-6-audit.md`.

---

## BUG-01 — Past Appointment Booking & Rescheduling Allowed

- **Severity:** P1 (High — scheduling integrity)
- **Files:** `backend/app/services/scheduling_service.py`
- **Original behavior:** `book_appointment()` and `reschedule_appointment()` normalized timestamps to UTC and checked resource overlap, but did not check whether `start_utc <= utc_now()`.
- **Root cause:** Missing future-time guard before overlap check and insert/update.
- **Fix:** Added `if start_utc <= utc_now(): raise AppError(..., status_code=400, error_code="past_appointment_forbidden")` in both `book_appointment()` and `reschedule_appointment()`.
- **Regression tests:** `test_book_appointment_rejects_past_timestamp`, `test_reschedule_appointment_rejects_past_timestamp` in `backend/tests/test_phase6_security_regression.py`.
- **Status:** Verified (offline unit tests).

---

## BUG-02 — Ordinary Lead PATCH Allowed Clearing Opt-Out

- **Severity:** P1 (High — consent & compliance invariant)
- **Files:** `backend/app/services/lead_service.py`
- **Original behavior:** `update_lead()` applied every field present in `LeadUpdate`, allowing `PATCH /api/v1/leads/{lead_id}` with `{"opted_out": false}` to silently clear a recorded opt-out without authorization or audit trail.
- **Root cause:** Missing immutability check on `lead.opted_out` inside `LeadService.update_lead()`.
- **Fix:** Added guard rejecting `lead.opted_out and updates.get("opted_out") is False` with HTTP `403` (`error_code="opt_out_immutable"`).
- **Regression test:** `test_update_lead_blocks_clearing_opt_out` in `backend/tests/test_phase6_security_regression.py`.
- **Status:** Verified (offline unit test).

---

## BUG-03 — Unreachable PostgreSQL Returned Raw HTTP 500 Instead of 503

- **Severity:** P1 (High — error handling & UX clarity; reproduced live via user screenshot on `http://localhost:5173`)
- **Files:** `backend/app/core/exceptions.py`, `frontend/src/features/dashboard/OverviewPage.tsx`
- **Original behavior:** When PostgreSQL was offline, `/api/v1/leads` and dashboard endpoints raised `sqlalchemy.exc.OperationalError`, which fell through to the catch-all handler and returned HTTP `500` `"An unexpected internal error occurred."`
- **Root cause:** No explicit FastAPI exception handler registered for `OperationalError` / `SQLAlchemyError`.
- **Fix:** Registered explicit handlers returning HTTP `503` with `error.code = "database_unavailable"` and an actionable message without leaking credentials or stack traces. Updated `OverviewPage.tsx` connection card instructions accordingly.
- **Regression test:** `test_database_operational_error_returns_503_not_500` in `backend/tests/test_phase6_security_regression.py`.
- **Status:** Verified (regression test + live HTTP probe).

---

## Earlier Phase Fixes (Summary)

- **Alembic doubled `ck_` constraint prefixes** (`0001_initial_schema.py`) — caught via offline `alembic upgrade head --sql` and fixed.
- **Phase 3 eval assertion count mismatch** (`test_phase3_unit.py`: `11/11` → `13/13`) — caught by running pytest and fixed.
- **Frontend TypeScript errors** (`TS6133` unused `React` import in `AppLayout.tsx`, `TS2339` missing `vite/client` types) — caught via `tsc --noEmit` and fixed.
