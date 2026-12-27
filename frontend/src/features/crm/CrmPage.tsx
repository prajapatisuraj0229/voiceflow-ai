import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api-client";
import { formatDateTime } from "@/lib/formatters";
import type { CrmSyncRecord, PaginatedResponse, SettingsStatus } from "@/types/api";
import { Card, EmptyState, ErrorBanner, LoadingRows, StatusBadge } from "@/components/ui/primitives";

export function CrmPage() {
  const qc = useQueryClient();
  const settingsQuery = useQuery({
    queryKey: ["settings-status"],
    queryFn: () => apiRequest<SettingsStatus>("/api/v1/settings/status"),
  });
  const syncQuery = useQuery({
    queryKey: ["crm-sync-records"],
    queryFn: () => apiRequest<PaginatedResponse<CrmSyncRecord>>("/api/v1/crm/sync-records?limit=50"),
  });

  const retryMutation = useMutation({
    mutationFn: (leadId: string) =>
      apiRequest(`/api/v1/crm/leads/${leadId}/sync?force=true`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["crm-sync-records"] }),
  });

  const provider = settingsQuery.data?.crm_provider ?? "mock";
  const isSimulated = provider === "mock";

  return (
    <div className="space-y-4">
      <Card title="CRM Integration Status">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className="font-medium text-[#101828]">Provider: {provider}</span>
          <StatusBadge
            label={isSimulated ? "simulated (mock mode)" : "live hubspot mode"}
            tone={isSimulated ? "indigo" : "warning"}
          />
        </div>
        <p className="mt-2 text-xs text-[#667085]">
          Access tokens are never exposed to the browser. Ambiguous create outcomes enter conflict state for reconciliation.
        </p>
      </Card>

      {syncQuery.isError && (
        <ErrorBanner message={syncQuery.error instanceof Error ? syncQuery.error.message : "Failed to load CRM sync records."} />
      )}

      <Card title={`Synchronization Records (${syncQuery.data?.meta.total ?? 0})`}>
        {syncQuery.isLoading ? (
          <LoadingRows count={4} />
        ) : (syncQuery.data?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No CRM sync records yet"
            description="Qualify a lead or trigger synchronization from the CRM API to see mappings here."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#E4E7EC] text-xs font-medium text-[#667085]">
                <tr>
                  <th className="py-2 pr-4">Lead</th>
                  <th className="py-2 pr-4">External ID</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Attempts</th>
                  <th className="py-2 pr-4">Last Synced</th>
                  <th className="py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4E7EC]">
                {syncQuery.data!.items.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2.5 pr-4 font-mono text-xs">{r.lead_id.slice(0, 8)}…</td>
                    <td className="py-2.5 pr-4 font-mono text-xs">
                      {r.external_record_id ?? "—"} {r.is_simulated && <StatusBadge label="simulated" tone="indigo" />}
                    </td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge label={r.sync_status} />
                    </td>
                    <td className="py-2.5 pr-4">{r.attempt_count}</td>
                    <td className="py-2.5 pr-4 text-[#667085]">{formatDateTime(r.last_synced_at)}</td>
                    <td className="py-2.5">
                      <button
                        type="button"
                        onClick={() => retryMutation.mutate(r.lead_id)}
                        disabled={retryMutation.isPending}
                        className="rounded-md border border-[#E4E7EC] px-2.5 py-1 text-xs font-medium hover:bg-slate-50"
                      >
                        Sync Now
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
