import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api-client";
import { formatDateTime } from "@/lib/formatters";
import { Card, EmptyState, ErrorBanner, LoadingRows, StatusBadge } from "@/components/ui/primitives";

interface SequenceItem {
  id: string;
  name: string;
  trigger_condition: string;
  enabled: boolean;
  max_duration_days: number;
  max_steps: number;
}

interface EnrollmentItem {
  id: string;
  lead_id: string;
  sequence_id: string;
  current_step: number;
  execution_version: number;
  status: string;
  next_execution_at: string | null;
  cancellation_reason: string | null;
}

export function FollowUpsPage() {
  const qc = useQueryClient();
  const seqQuery = useQuery({
    queryKey: ["follow-up-sequences"],
    queryFn: () => apiRequest<{ items: SequenceItem[] }>("/api/v1/follow-ups/sequences"),
  });
  const enrQuery = useQuery({
    queryKey: ["follow-up-enrollments"],
    queryFn: () => apiRequest<{ items: EnrollmentItem[] }>("/api/v1/follow-ups/enrollments"),
  });

  const actionMutation = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "pause" | "resume" | "cancel" }) =>
      apiRequest(`/api/v1/follow-ups/${id}/${action}`, {
        method: "POST",
        body: action === "cancel" ? JSON.stringify({ reason: "canceled_by_operator" }) : undefined,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["follow-up-enrollments"] }),
  });

  return (
    <div className="space-y-4">
      {(seqQuery.isError || enrQuery.isError) && (
        <ErrorBanner message="Unable to load follow-up data from backend." />
      )}
      <Card title="Follow-Up Sequences" subtitle="Automated sequences are disabled by default for safety">
        {seqQuery.isLoading ? (
          <LoadingRows count={2} />
        ) : (seqQuery.data?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No sequences configured"
            description="Create or seed a follow-up sequence to manage consent-gated reminders."
          />
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {seqQuery.data!.items.map((s) => (
              <div key={s.id} className="rounded-lg border border-[#E4E7EC] p-4 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-[#101828]">{s.name}</span>
                  <StatusBadge label={s.enabled ? "enabled" : "disabled"} tone={s.enabled ? "success" : "neutral"} />
                </div>
                <p className="mt-1 text-[#667085]">
                  Trigger: {s.trigger_condition} · Max {s.max_steps} steps · {s.max_duration_days} days
                </p>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card title="Enrollments">
        {enrQuery.isLoading ? (
          <LoadingRows count={3} />
        ) : (enrQuery.data?.items.length ?? 0) === 0 ? (
          <EmptyState title="No active enrollments" description="Eligible consented leads appear here once enrolled." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#E4E7EC] text-xs font-medium text-[#667085]">
                <tr>
                  <th className="py-2 pr-4">Lead ID</th>
                  <th className="py-2 pr-4">Step</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Next Run</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4E7EC]">
                {enrQuery.data!.items.map((e) => (
                  <tr key={e.id}>
                    <td className="py-2.5 pr-4 font-mono text-xs">{e.lead_id.slice(0, 8)}…</td>
                    <td className="py-2.5 pr-4">{e.current_step}</td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge label={e.status} />
                    </td>
                    <td className="py-2.5 pr-4 text-[#667085]">{formatDateTime(e.next_execution_at)}</td>
                    <td className="flex gap-1.5 py-2.5">
                      {e.status === "active" && (
                        <button
                          type="button"
                          onClick={() => actionMutation.mutate({ id: e.id, action: "pause" })}
                          className="rounded border border-[#E4E7EC] px-2 py-1 text-xs hover:bg-slate-50"
                        >
                          Pause
                        </button>
                      )}
                      {e.status === "paused" && (
                        <button
                          type="button"
                          onClick={() => actionMutation.mutate({ id: e.id, action: "resume" })}
                          className="rounded border border-[#E4E7EC] px-2 py-1 text-xs hover:bg-slate-50"
                        >
                          Resume
                        </button>
                      )}
                      {e.status !== "canceled" && (
                        <button
                          type="button"
                          onClick={() => actionMutation.mutate({ id: e.id, action: "cancel" })}
                          className="rounded border border-red-200 px-2 py-1 text-xs text-red-700 hover:bg-red-50"
                        >
                          Cancel
                        </button>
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
