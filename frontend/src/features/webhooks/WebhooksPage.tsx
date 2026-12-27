import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api-client";
import { formatDateTime } from "@/lib/formatters";
import type { OutboxJob, PaginatedResponse, TelephonyHealth, WebhookEvent } from "@/types/api";
import {
  Card,
  EmptyState,
  ErrorBanner,
  KpiCard,
  LoadingRows,
  StatusBadge,
} from "@/components/ui/primitives";

export function WebhooksPage() {
  const healthQuery = useQuery({
    queryKey: ["telephony-health"],
    queryFn: () => apiRequest<TelephonyHealth>("/api/v1/telephony/health"),
  });
  const eventsQuery = useQuery({
    queryKey: ["webhook-events"],
    queryFn: () => apiRequest<PaginatedResponse<WebhookEvent>>("/api/v1/webhook-events?limit=50"),
  });
  const jobsQuery = useQuery({
    queryKey: ["outbox-jobs"],
    queryFn: () => apiRequest<PaginatedResponse<OutboxJob>>("/api/v1/jobs?limit=50"),
  });

  const h = healthQuery.data;

  return (
    <div className="space-y-4">
      {(healthQuery.isError || eventsQuery.isError) && (
        <ErrorBanner message="Unable to load webhook monitoring data from backend." />
      )}

      {h && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard label="Incoming Events Total" value={h.webhook_events.incoming_events_total} />
          <KpiCard label="Unique Accepted" value={h.webhook_events.accepted_unique_events} />
          <KpiCard label="Duplicates Observed" value={h.webhook_events.duplicate_deliveries_observed} />
          <KpiCard label="Uncertain Outcomes" value={h.uncertain_outcomes.total} />
        </div>
      )}

      <Card
        title="Webhook Events"
        subtitle="Sanitized event metadata only — raw payloads and phone numbers are redacted"
      >
        {eventsQuery.isLoading ? (
          <LoadingRows count={4} />
        ) : (eventsQuery.data?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No webhook events recorded"
            description="Run the Duplicate SMS Webhook Prevention scenario in Demo Playground to inspect idempotency live."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#E4E7EC] text-xs font-medium text-[#667085]">
                <tr>
                  <th className="py-2 pr-4">External Event ID</th>
                  <th className="py-2 pr-4">Provider</th>
                  <th className="py-2 pr-4">Type</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Duplicates</th>
                  <th className="py-2">Received</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4E7EC]">
                {eventsQuery.data!.items.map((ev) => (
                  <tr key={ev.id}>
                    <td className="py-2.5 pr-4 font-mono text-xs">{ev.external_event_id}</td>
                    <td className="py-2.5 pr-4">
                      {ev.provider} {ev.is_simulated && <StatusBadge label="simulated" tone="indigo" />}
                    </td>
                    <td className="py-2.5 pr-4">{ev.event_type}</td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge label={ev.processing_status} />
                    </td>
                    <td className="py-2.5 pr-4">
                      <span className="font-medium">{ev.duplicate_count}</span>
                      {ev.duplicate_count > 0 && (
                        <span className="ml-2 text-xs text-[#667085]">
                          Duplicate event received. Existing processing job retained.
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 text-[#667085]">{formatDateTime(ev.received_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card title="Durable Outbox Jobs">
        {jobsQuery.isLoading ? (
          <LoadingRows count={3} />
        ) : (jobsQuery.data?.items.length ?? 0) === 0 ? (
          <EmptyState title="No outbox jobs" description="Jobs created by webhooks and outbound requests appear here." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#E4E7EC] text-xs font-medium text-[#667085]">
                <tr>
                  <th className="py-2 pr-4">Job Type</th>
                  <th className="py-2 pr-4">Dedup Key</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Attempts</th>
                  <th className="py-2">Last Error</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4E7EC]">
                {jobsQuery.data!.items.map((j) => (
                  <tr key={j.id}>
                    <td className="py-2.5 pr-4 text-xs font-medium">{j.job_type}</td>
                    <td className="py-2.5 pr-4 font-mono text-xs">{j.deduplication_key}</td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge label={j.status} />
                    </td>
                    <td className="py-2.5 pr-4">
                      {j.attempt_count}/{j.max_attempts}
                    </td>
                    <td className="py-2.5 text-xs text-red-700">{j.last_error ?? "—"}</td>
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
