# Lead Qualification Rules — VoiceFlow AI (Phase 3)

Qualification is deterministic and auditable (`app/services/ai/qualification_service.py`). The LLM extracts candidate attributes; application code assigns the status and stores reasons in `lead_qualifications`.

| Status | Rule |
| --- | --- |
| `opted_out` | `lead.opted_out == True` (score `0`) |
| `human_review_required` | Explicit human assistance, quote request, or complaint |
| `callback_requested` | Callback requested and insurance category identified |
| `qualified` | Non-`other` category + policy requirement + timeframe provided |
| `information_required` | Missing one or more required attributes |

**Score disclaimer:** `priority_score` (0–100) is strictly an **operational prioritization metric**. It is never used for insurance eligibility, underwriting, pricing, or coverage decisions, and never uses protected characteristics.
