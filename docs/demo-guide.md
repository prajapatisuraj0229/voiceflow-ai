# Demo Guide — VoiceFlow AI (Phase 2)

No paid Twilio, OpenAI, or CRM credentials are required.

## 1. Start the Stack

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec backend alembic upgrade head
```

## 2. Run the Reproducible Duplicate SMS Webhook Prevention Demo

```bash
docker compose exec backend python -m app.demo.run_phase2_demo
```

The CLI:
1. Submits **10 concurrent** inbound SMS webhooks with the same `MessageSid` (`SMDEMO_DUPLICATE_TEST_0001`).
2. Drains the durable PostgreSQL outbox worker.
3. Queries PostgreSQL and prints counts confirming:
   - `1` inbound message
   - `1` processing job
   - `1` outbound reply intent (from `rule_based_v1`)
   - `9` duplicate observations recorded
4. Simulates an inbound IVR call and DTMF option `0` (creating a deduplicated `CallbackRequest`).

## 3. Useful Inspection & Shutdown Commands

```bash
# Inspect monitoring API
curl http://localhost:8000/api/v1/telephony/health
curl http://localhost:8000/api/v1/webhook-events
curl http://localhost:8000/api/v1/jobs

# Tail worker logs
docker compose logs -f worker

# Run full test suite against isolated Postgres test DB
TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/voiceflow_ai_test" \
  uv run --directory backend pytest

# Stop environment
docker compose down
```
