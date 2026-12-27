# CRM Integration Architecture — VoiceFlow AI (Phase 4)

```mermaid
sequenceDiagram
    participant API as Qualification / API
    participant DB as PostgreSQL
    participant SVC as CrmSynchronizationService
    participant CRM as HubSpot / Mock CRM
    API->>DB: Save lead qualification + CrmSyncRecord(pending)
    SVC->>DB: Compute SHA-256 payload fingerprint
    alt Unchanged since last sync
        SVC-->>API: skipped_unchanged
    else Create / Update needed
        SVC->>CRM: sync_lead(known_external_id)
        alt Success
            CRM-->>SVC: external_id
            SVC->>DB: Mark SYNCED + increment version + LeadActivityEvent
        else Ambiguous timeout on create
            CRM-->>SVC: CRMAmbiguousOutcomeError
            SVC->>DB: Mark CONFLICT (reconcile before retry!)
        end
    end
```

- **Explicit modes:** `CRM_PROVIDER=mock` (`MockCRMProvider`, default) vs. `CRM_PROVIDER=hubspot` (`HubSpotCRMProvider`). Zero silent fallback.
- **HubSpot custom properties:** Inspects `/crm/v3/properties/contacts` before writing custom fields.
- **No blind create retries:** Ambiguous create timeouts transition to `conflict` so operators reconcile before retrying.
