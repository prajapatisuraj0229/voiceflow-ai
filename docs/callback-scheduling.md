# Callback Scheduling & Follow-Up Engine — VoiceFlow AI (Phase 4)

## Callback Scheduling (`SchedulingService`)
- Uses `LocalCalendarProvider` backed by PostgreSQL with IANA timezone and DST-aware slot generation (`DEFAULT_AGENCY_TIMEZONE=America/New_York`).
- Stores `scheduled_at` and `end_at` in UTC (`TIMESTAMPTZ`).
- Prevents double-booking via transactional overlap checks using `SELECT ... FOR UPDATE`.
- Optional Google Calendar mode (`CALENDAR_PROVIDER=google`) requires `GOOGLE_CALENDAR_ID` and `GOOGLE_CALENDAR_CREDENTIALS_PATH`.

## Follow-Up Engine (`FollowUpService`)
- Disabled by default (`FOLLOW_UP_ENABLED=false`).
- Unique enrollment `(lead_id, sequence_id)` and unique logical job `(enrollment_id, sequence_step_id, execution_version)`.
- Requires recorded consent, `opted_out=false`, no active human handoff, and an enabled sequence.
- Quiet hours helper (`is_within_quiet_hours`) respects the customer's IANA timezone and DST transitions.
