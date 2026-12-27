# Known Limitations — VoiceFlow AI (End of Phase 6)

1. **Docker Desktop / PostgreSQL not running in this environment:** Live Alembic migrations (`0001`–`0004`), the 24 PostgreSQL integration/concurrency tests, live demo CLI execution, and live Playwright browser screenshots were **not** executed locally.
2. **External APIs remain simulated by default:** Twilio, OpenAI, Retell AI, HubSpot, and Google Calendar adapters are implemented behind clean interfaces, but live calls were **not** executed without authorized credentials.
3. **Single-workspace authentication:** `/api/v1/*` uses a shared `APP_API_KEY` (`X-API-Key`). Full multi-tenant RBAC and cookie/JWT sessions are not implemented.
4. **No exactly-once external SMS guarantee:** Internal DB constraints guarantee exactly one processing job and reply intent per unique `(provider, MessageSid)`. External SMS carriers remain at-least-once; ambiguous timeouts are marked `delivery_unknown` for manual review.
5. **npm audit warnings:** `npm install` reported `6 vulnerabilities (1 moderate, 3 high, 2 critical)` in transitive packages; evaluate carefully before production deployment.
6. **Frontend bundle chunk size:** Single production JS bundle is `764.09 kB` (`gzip 219.52 kB`); route-level code splitting via `React.lazy()` is recommended as a follow-up.
7. **Internship IP notice:** Original prototype baseline (`fa056d3`, `archive/ts-prototype-v1`, `legacy-ts-prototype-v1.0.0`) came from an internship project; confirm publication rights before pushing to a public repository.
