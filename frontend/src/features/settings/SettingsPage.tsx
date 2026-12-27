import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, getSessionApiKey, setSessionApiKey } from "@/lib/api-client";
import type { SettingsStatus } from "@/types/api";
import { Card, ErrorBanner, LoadingRows, StatusBadge } from "@/components/ui/primitives";

export function SettingsPage() {
  const qc = useQueryClient();
  const [apiKeyInput, setApiKeyInput] = useState(getSessionApiKey() ?? "");
  const [savedNotice, setSavedNotice] = useState(false);

  const query = useQuery({
    queryKey: ["settings-status"],
    queryFn: () => apiRequest<SettingsStatus>("/api/v1/settings/status"),
    retry: false,
  });

  const handleSaveKey = () => {
    setSessionApiKey(apiKeyInput);
    setSavedNotice(true);
    qc.invalidateQueries();
    window.setTimeout(() => setSavedNotice(false), 2500);
  };

  const s = query.data;

  return (
    <div className="space-y-4">
      <Card
        title="Session Authentication"
        subtitle="Optional in local dev mode. Stored in browser memory only — never written to localStorage or cookies."
      >
        <div className="flex flex-wrap gap-2">
          <input
            type="password"
            value={apiKeyInput}
            onChange={(e) => setApiKeyInput(e.target.value)}
            placeholder="X-API-Key (if APP_API_KEY is configured)"
            aria-label="Session API Key"
            className="w-full max-w-sm rounded-lg border border-[#E4E7EC] px-3 py-2 text-sm"
          />
          <button
            type="button"
            onClick={handleSaveKey}
            className="rounded-lg bg-[#4F46E5] px-4 py-2 text-sm font-medium text-white hover:bg-[#4338CA]"
          >
            Apply Key
          </button>
          {savedNotice && <StatusBadge label="applied" tone="success" />}
        </div>
      </Card>

      <Card
        title="Deployment Configuration (Read-Only)"
        subtitle="Secrets, access tokens, and database credentials are never exposed to the browser"
      >
        {query.isLoading ? (
          <LoadingRows count={5} />
        ) : query.isError ? (
          <ErrorBanner
            message={
              query.error instanceof Error ? query.error.message : "Unable to load deployment status."
            }
          />
        ) : s ? (
          <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2 lg:grid-cols-3">
            {[
              ["Environment", s.app_env],
              ["Version", s.app_version],
              ["Demo Mode", s.demo_mode ? "Enabled" : "Disabled"],
              ["Telephony Provider", s.telephony_provider],
              ["LLM Provider", `${s.llm_provider} (${s.llm_model})`],
              ["Voice Provider", `${s.voice_provider} (${s.voice_agent_enabled ? "enabled" : "disabled"})`],
              ["CRM Provider", s.crm_provider],
              ["Calendar Provider", s.calendar_provider],
              ["Live Outreach", s.live_outreach_enabled ? "Enabled" : "Disabled"],
              ["Follow-up Engine", s.follow_up_enabled ? "Enabled" : "Disabled"],
              ["Webhook Signatures", s.webhook_signature_validation ? "Required" : "Skipped (dev)"],
              ["Agency Timezone", s.default_agency_timezone],
            ].map(([label, value]) => (
              <div key={label} className="rounded-lg border border-[#E4E7EC] p-3">
                <dt className="text-xs text-[#667085]">{label}</dt>
                <dd className="mt-0.5 font-medium text-[#101828]">{value}</dd>
              </div>
            ))}
          </dl>
        ) : null}
      </Card>
    </div>
  );
}
