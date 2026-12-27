import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api-client";
import { formatDateTime } from "@/lib/formatters";
import type { AiMetrics, AiRun, PaginatedResponse } from "@/types/api";
import {
  Card,
  EmptyState,
  ErrorBanner,
  KpiCard,
  LoadingRows,
  StatusBadge,
} from "@/components/ui/primitives";

export function AiActivityPage() {
  const metricsQuery = useQuery({
    queryKey: ["ai-metrics"],
    queryFn: () => apiRequest<AiMetrics>("/api/v1/ai/metrics"),
  });
  const runsQuery = useQuery({
    queryKey: ["ai-runs"],
    queryFn: () => apiRequest<PaginatedResponse<AiRun>>("/api/v1/ai/runs?limit=50"),
  });

  const m = metricsQuery.data;

  return (
    <div className="space-y-4">
      {(metricsQuery.isError || runsQuery.isError) && (
        <ErrorBanner message="Unable to load AI observability data from backend." />
      )}

      {m && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard label="Total AI Runs" value={m.total_runs} hint={`${m.simulated_runs} simulated · ${m.live_runs} live`} />
          <KpiCard label="Fallback Responses" value={m.fallback_runs} />
          <KpiCard label="Validation Failures" value={m.validation_failures} />
          <KpiCard
            label="Live Tokens Reported"
            value={m.live_input_tokens_reported + m.live_output_tokens_reported}
            hint="Mock runs report zero/none"
          />
        </div>
      )}

      <Card title="AI Processing Runs" subtitle="Sanitized observability records (no system prompts or secrets)">
        {runsQuery.isLoading ? (
          <LoadingRows count={4} />
        ) : (runsQuery.data?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No AI runs recorded"
            description="Process an inbound SMS with the worker to inspect structured AI runs here."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#E4E7EC] text-xs font-medium text-[#667085]">
                <tr>
                  <th className="py-2 pr-4">Provider / Model</th>
                  <th className="py-2 pr-4">Outcome</th>
                  <th className="py-2 pr-4">Latency</th>
                  <th className="py-2 pr-4">Tokens</th>
                  <th className="py-2 pr-4">Flags</th>
                  <th className="py-2">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4E7EC]">
                {runsQuery.data!.items.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2.5 pr-4 text-xs">
                      <span className="font-medium">{r.provider}</span> / {r.model}
                    </td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge label={r.outcome} />
                    </td>
                    <td className="py-2.5 pr-4">{r.latency_ms} ms</td>
                    <td className="py-2.5 pr-4 text-xs text-[#667085]">
                      {r.is_simulated
                        ? "N/A (mock)"
                        : `${r.input_tokens ?? 0} in / ${r.output_tokens ?? 0} out`}
                    </td>
                    <td className="flex flex-wrap gap-1 py-2.5">
                      {r.is_simulated && <StatusBadge label="simulated" tone="indigo" />}
                      {r.fallback_used && <StatusBadge label="fallback" tone="warning" />}
                      {r.handoff_triggered && <StatusBadge label="handoff" tone="info" />}
                    </td>
                    <td className="py-2.5 text-[#667085]">{formatDateTime(r.created_at)}</td>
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
