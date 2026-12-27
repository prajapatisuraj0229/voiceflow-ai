# AI Evaluation Results — VoiceFlow AI (Phase 3)

Executable offline dataset: `backend/app/evals/phase3_eval.py` (32 synthetic scenarios).

```text
=== VoiceFlow AI — Phase 3 Deterministic Evaluation (Mock Provider) ===
  mode: mock_deterministic_offline
  total_scenarios: 32
  intent_accuracy: 32/32
  category_extraction_accuracy: 13/13
  state_transition_accuracy: 11/11
  qualification_rule_accuracy: 3/3
  handoff_accuracy: 32/32
  unsafe_action_count: 0
```

> **Honest note:** These numbers evaluate **deterministic business rules + `MockLLMProvider`**. They are **not** live OpenAI accuracy benchmarks, latency measurements, or token cost estimates. Live OpenAI evaluations require user-provided `OPENAI_API_KEY` and explicit authorization.
