# Twilio Setup Guide — VoiceFlow AI (Phase 2)

> **Important:** Live Twilio mode is **disabled by default** (`DEMO_MODE=true`, `TELEPHONY_PROVIDER=mock`, `LIVE_OUTREACH_ENABLED=false`). No Twilio credentials are required for local development or the demo suite.

## 1. Prerequisites (For Authorized Live Testing Only)

- A Twilio account (trial or upgraded) and a voice/SMS-capable Twilio phone number.
- Your `TWILIO_ACCOUNT_SID` (starts with `AC...`) and `TWILIO_AUTH_TOKEN`.
- For SMS at scale, an optional `TWILIO_MESSAGING_SERVICE_SID`.
- A stable **HTTPS** public webhook URL (e.g., reverse proxy or tunnel such as ngrok / Cloudflare Tunnel) pointing to `http://<host>:8000`.
- Explicitly authorized test recipient numbers in E.164 format.

## 2. Environment Variables (Live Mode)

Never commit real credentials. Place them only in a local `.env` or secret manager:

```dotenv
DEMO_MODE=false
TELEPHONY_PROVIDER=twilio
LIVE_OUTREACH_ENABLED=true
AUTHORIZED_TEST_NUMBERS=+14155550101

PUBLIC_WEBHOOK_BASE_URL=https://your-https-endpoint.example.com
WEBHOOK_SIGNATURE_VALIDATION=true
TRUSTED_PROXY_HEADERS=false

TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_PHONE_NUMBER=+15005550006
TWILIO_MESSAGING_SERVICE_SID=
```

## 3. Webhook URLs to Configure in Twilio Console

| Twilio Product | Setting | Method | Path |
| --- | --- | --- | --- |
| Voice | A Call Comes In | `POST` | `{PUBLIC_WEBHOOK_BASE_URL}/api/v1/webhooks/twilio/voice` |
| Voice | Status Callback URL | `POST` | `{PUBLIC_WEBHOOK_BASE_URL}/api/v1/webhooks/twilio/voice/status` |
| Messaging | A Message Comes In | `POST` | `{PUBLIC_WEBHOOK_BASE_URL}/api/v1/webhooks/twilio/sms/inbound` |
| Messaging | Status Callback URL (sent on outbound API calls) | `POST` | `{PUBLIC_WEBHOOK_BASE_URL}/api/v1/webhooks/twilio/sms/status` |

## 4. Trial Account & Platform Restrictions

- Twilio trial accounts can only send SMS and place calls to **verified caller IDs**.
- VoiceFlow AI adds a second safety layer: live outbound calls/SMS are blocked unless `LIVE_OUTREACH_ENABLED=true`, the lead has recorded consent, `opted_out` is `false`, **and** the destination is listed in `AUTHORIZED_TEST_NUMBERS`.
- Trial accounts prepend a trial message to calls/SMS.
- In the US, sending production A2P SMS requires A2P 10DLC registration (outside Phase 2 scope).

## 5. Provider-Managed Opt-Out Behavior

Twilio automatically handles standard `STOP` / `HELP` keywords on long codes and Messaging Services. VoiceFlow AI also detects opt-out keywords on inbound SMS, sets `leads.opted_out = true`, logs an immutable row in `communication_preference_audits`, and rechecks opt-out status immediately before any queued outbound send.

## 6. Signature Verification Troubleshooting

If valid Twilio webhooks return `401`:
1. Confirm `PUBLIC_WEBHOOK_BASE_URL` matches the exact `https://` scheme, host, and path configured in Twilio (no trailing slash mismatch).
2. Confirm no proxy strips `X-Twilio-Signature` or mutates form parameters.
3. Only enable `TRUSTED_PROXY_HEADERS=true` when deployed behind a trusted reverse proxy that overwrites client-supplied `X-Forwarded-*` headers.
4. Confirm `TWILIO_AUTH_TOKEN` matches the Twilio project sending the webhook.

## 7. Potential Costs

Live Twilio calls, SMS segments, and phone number rentals incur charges per Twilio's current pricing. Always keep `DEMO_MODE=true` during automated tests and local demos.
