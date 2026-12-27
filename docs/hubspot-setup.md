# HubSpot Setup Guide — VoiceFlow AI (Phase 4)

Default mode is `CRM_PROVIDER=mock` (no credentials required). For authorized HubSpot live testing:

```dotenv
CRM_PROVIDER=hubspot
CRM_SYNC_ENABLED=true
HUBSPOT_ACCESS_TOKEN=<private-app-token>
HUBSPOT_BASE_URL=https://api.hubapi.com
```

Required HubSpot Private App scopes:
- `crm.objects.contacts.read`
- `crm.objects.contacts.write`
- `crm.schemas.contacts.read`

Optional custom contact properties (written only if already present in HubSpot):
- `voiceflow_lead_id` (Single-line text)
- `insurance_category` (Single-line text or dropdown)
- `voiceflow_lead_status` (Single-line text)

Never commit `HUBSPOT_ACCESS_TOKEN`.
