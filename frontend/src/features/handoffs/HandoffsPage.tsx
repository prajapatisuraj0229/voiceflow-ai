import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api-client";
import { formatDateTime } from "@/lib/formatters";
import type { HandoffTask, PaginatedResponse } from "@/types/api";
import { Card, EmptyState, ErrorBanner, LoadingRows, StatusBadge } from "@/components/ui/primitives";

export function HandoffsPage() {
  const qc = useQueryClient();
  const [assignee, setAssignee] = useState("agent-alex");
  const query = useQuery({
    queryKey: ["handoffs"],
    queryFn: () => apiRequest<PaginatedResponse<HandoffTask>>("/api/v1/handoffs?limit=50"),
  });

  const assignMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/api/v1/handoffs/${id}/assign`, {
        method: "POST",
        body: JSON.stringify({ assigned_to: assignee }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["handoffs"] }),
  });

  const ackMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/api/v1/handoffs/${id}/acknowledge`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["handoffs"] }),
  });

  const completeMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/api/v1/handoffs/${id}/complete`, {
        method: "POST",
        body: JSON.stringify({ resolution_notes: "Resolved via dashboard." }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["handoffs"] }),
  });

  return (
    <div className="space-y-4">
      {query.isError && <ErrorBanner message="Unable to load human handoff queue." />}
      <div className="flex items-center gap-2 text-xs">
        <label htmlFor="assignee-input" className="text-[#667085]">
          Default assignee
        </label>
        <input
          id="assignee-input"
          value={assignee}
          onChange={(e) => setAssignee(e.target.value)}
          className="rounded-md border border-[#E4E7EC] bg-white px-2.5 py-1"
        />
      </div>

      <Card title={`Human Handoff Queue (${query.data?.meta.total ?? 0})`}>
        {query.isLoading ? (
          <LoadingRows count={3} />
        ) : (query.data?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No open handoff tasks"
            description="Conversations escalated by customers or safety rules appear here."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#E4E7EC] text-xs font-medium text-[#667085]">
                <tr>
                  <th className="py-2 pr-4">Reason</th>
                  <th className="py-2 pr-4">Priority</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Assignee</th>
                  <th className="py-2 pr-4">Created</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4E7EC]">
                {query.data!.items.map((h) => (
                  <tr key={h.id}>
                    <td className="py-2.5 pr-4 font-medium">{h.reason}</td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge label={h.priority} />
                    </td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge label={h.status} />
                    </td>
                    <td className="py-2.5 pr-4 text-xs text-[#667085]">{h.assigned_to ?? "—"}</td>
                    <td className="py-2.5 pr-4 text-xs text-[#667085]">{formatDateTime(h.created_at)}</td>
                    <td className="flex flex-wrap gap-1.5 py-2.5">
                      {h.status !== "resolved" && (
                        <>
                          <button
                            type="button"
                            onClick={() => assignMutation.mutate(h.id)}
                            className="rounded border border-[#E4E7EC] px-2 py-1 text-xs hover:bg-slate-50"
                          >
                            Assign
                          </button>
                          <button
                            type="button"
                            onClick={() => ackMutation.mutate(h.id)}
                            className="rounded border border-[#E4E7EC] px-2 py-1 text-xs hover:bg-slate-50"
                          >
                            Acknowledge
                          </button>
                          <button
                            type="button"
                            onClick={() => completeMutation.mutate(h.id)}
                            className="rounded bg-[#4F46E5] px-2 py-1 text-xs text-white hover:bg-[#4338CA]"
                          >
                            Complete
                          </button>
                        </>
                      )}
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
