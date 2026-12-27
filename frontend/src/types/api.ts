export interface PageMeta {
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface PaginatedResponse<T> {
  items: T[];
  meta: PageMeta;
}

export interface Lead {
  id: string;
  full_name: string;
  phone_number: string;
  email: string | null;
  insurance_category: string;
  lead_status: string;
  qualification_status: string;
  outreach_consent: boolean;
  opted_out: boolean;
  consent_source: string | null;
  consent_recorded_at: string | null;
  opted_out_at: string | null;
  timezone: string;
  created_at: string;
  updated_at: string;
}

export interface Conversation {
  id: string;
  lead_id: string;
  channel: string;
  status: string;
  state: string;
  version: number;
  human_controlled: boolean;
  handoff_status: string | null;
  pending_question: string | null;
  customer_attributes: Record<string, unknown>;
  summary_json: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface Message {
  id: string;
  conversation_id: string;
  direction: "inbound" | "outbound";
  provider: string;
  provider_message_id: string | null;
  content: string;
  delivery_status: string;
  is_simulated: boolean;
  response_engine: string | null;
  failure_code: string | null;
  failure_reason: string | null;
  created_at: string;
}

export interface CallRecord {
  id: string;
  lead_id: string;
  provider: string;
  provider_call_id: string | null;
  direction: "inbound" | "outbound";
  status: string;
  purpose: string | null;
  is_simulated: boolean;
  duration_seconds: number | null;
  started_at: string | null;
  completed_at: string | null;
  ivr_selection: string | null;
  ivr_attempts: number;
  failure_code: string | null;
  failure_reason: string | null;
  created_at: string;
}

export interface Appointment {
  id: string;
  lead_id: string;
  resource_id: string;
  scheduled_at: string;
  end_at: string | null;
  timezone: string;
  agency_timezone: string;
  status: string;
  notes: string | null;
}

export interface WebhookEvent {
  id: string;
  provider: string;
  event_type: string;
  external_event_id: string;
  processing_status: string;
  attempt_count: number;
  duplicate_count: number;
  is_simulated: boolean;
  signature_valid: boolean | null;
  sanitized_payload: Record<string, unknown>;
  received_at: string;
  processed_at: string | null;
}

export interface OutboxJob {
  id: string;
  source_event_id: string | null;
  job_type: string;
  deduplication_key: string;
  status: string;
  attempt_count: number;
  max_attempts: number;
  is_simulated: boolean;
  last_error: string | null;
  created_at: string;
}

export interface AiRun {
  id: string;
  conversation_id: string;
  provider: string;
  model: string;
  outcome: string;
  is_simulated: boolean;
  latency_ms: number;
  input_tokens: number | null;
  output_tokens: number | null;
  retry_count: number;
  validation_failed: boolean;
  fallback_used: boolean;
  handoff_triggered: boolean;
  error_summary: string | null;
  created_at: string;
}

export interface HandoffTask {
  id: string;
  conversation_id: string;
  lead_id: string;
  task_category: string;
  reason: string;
  priority: string;
  status: string;
  assigned_to: string | null;
  summary_snapshot: Record<string, unknown> | null;
  created_at: string;
}

export interface CrmSyncRecord {
  id: string;
  lead_id: string;
  provider: string;
  external_record_id: string | null;
  sync_status: string;
  last_synced_version: number;
  attempt_count: number;
  last_synced_at: string | null;
  last_error: string | null;
  is_simulated: boolean;
}

export interface WorkflowStatus {
  qualified_leads: number;
  crm_sync_pending: number;
  crm_sync_synced: number;
  crm_sync_failed: number;
  confirmed_appointments: number;
  active_enrollments: number;
  paused_enrollments: number;
  canceled_enrollments: number;
  pending_handoffs: number;
}

export interface TelephonyHealth {
  mode: "demo" | "live";
  provider: string;
  live_outreach_enabled: boolean;
  webhook_signature_validation: boolean;
  webhook_events: {
    accepted_unique_events: number;
    duplicate_deliveries_observed: number;
    incoming_events_total: number;
  };
  jobs: {
    pending: number;
    completed: number;
    failed_or_dead_letter: number;
  };
  uncertain_outcomes: {
    calls: number;
    messages: number;
    total: number;
  };
}

export interface AiMetrics {
  llm_provider: string;
  llm_model: string;
  voice_provider: string;
  voice_agent_enabled: boolean;
  total_runs: number;
  simulated_runs: number;
  live_runs: number;
  fallback_runs: number;
  validation_failures: number;
  handoff_triggered_runs: number;
  live_input_tokens_reported: number;
  live_output_tokens_reported: number;
}

export interface SettingsStatus {
  app_env: string;
  app_version: string;
  demo_mode: boolean;
  demo_endpoints_enabled: boolean;
  telephony_provider: string;
  llm_provider: string;
  llm_model: string;
  voice_provider: string;
  voice_agent_enabled: boolean;
  crm_provider: string;
  crm_sync_enabled: boolean;
  calendar_provider: string;
  live_outreach_enabled: boolean;
  follow_up_enabled: boolean;
  webhook_signature_validation: boolean;
  default_agency_timezone: string;
  api_key_configured: boolean;
}
