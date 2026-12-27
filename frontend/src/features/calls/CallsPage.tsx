import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api-client";
import { formatDateTime, formatDuration } from "@/lib/formatters";
import type { CallRecord, PaginatedResponse } from "@/types/api";
import {
  Card,
  EmptyState,
  ErrorBanner,
  LoadingRows,
  StatusBadge,
} from "@/components/ui/primitives";

export function CallsPage() {
  const [statusFilter, setStatusFilter] = useState("");
  const queryStr = statusFilter ? `?status=${statusFilter}&limit=50` : "?limit=50";

  const callsQuery = useQuery({
    queryKey: ["calls", statusFilter],
    queryFn: () => apiRequest<PaginatedResponse<CallRecord>>(`/api/v1/calls${queryStr}`),
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <label htmlFor="call-status-filter" className="text-xs font-medium text-[#667085]">
          Status
        </label>
        <select
          id="call-status-filter"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-[#E4E7EC] bg-white px-3 py-1.5 text-sm"
        >
          <option value="">All statuses</option>
          <option value="completed">Completed</option>
          <option value="queued">Queued</option>
          <option value="ringing">Ringing</option>
          <option value="no_answer">No answer</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      {callsQuery.isError && (
        <ErrorBanner message={callsQuery.error instanceof Error ? callsQuery.error.message : "Failed to load calls."} />
      )}

      <Card title={`Voice Calls (${callsQuery.data?.meta.total ?? 0})`}>
        {callsQuery.isLoading ? (
          <LoadingRows count={4} />
        ) : (callsQuery.data?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No call records"
            description="Simulate an inbound IVR call from the Demo Playground or seed demo records."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#E4E7EC] text-xs font-medium text-[#667085]">
                <tr>
                  <th className="py-2 pr-4">Direction</th>
                  <th className="py-2 pr-4">Provider</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Duration</th>
                  <th className="py-2 pr-4">IVR Selection</th>
                  <th className="py-2">Started</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4E7EC]">
                {callsQuery.data!.items.map((c) => (
                  <tr key={c.id}>
                    <td className="py-2.5 pr-4 capitalize">{c.direction}</td>
                    <td className="py-2.5 pr-4">
                      {c.provider} {c.is_simulated && <StatusBadge label="simulated" tone="indigo" />}
                    </td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge label={c.status} />
                    </td>
                    <td className="py-2.5 pr-4">{formatDuration(c.duration_seconds)}</td>
                    <td className="py-2.5 pr-4">{c.ivr_selection ?? "—"}</td>
                    <td className="py-2.5 text-[#667085]">{formatDateTime(c.started_at)}</td>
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
