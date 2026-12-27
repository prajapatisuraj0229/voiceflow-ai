import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api-client";
import { formatDateTime } from "@/lib/formatters";
import type { Appointment, PaginatedResponse } from "@/types/api";
import { Card, EmptyState, ErrorBanner, LoadingRows, StatusBadge } from "@/components/ui/primitives";

export function AppointmentsPage() {
  const qc = useQueryClient();
  const apptsQuery = useQuery({
    queryKey: ["appointments"],
    queryFn: () => apiRequest<PaginatedResponse<Appointment>>("/api/v1/appointments?limit=50"),
  });

  const cancelMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/api/v1/appointments/${id}/cancel`, {
        method: "POST",
        body: JSON.stringify({ reason: "canceled_from_dashboard" }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["appointments"] }),
  });

  return (
    <div className="space-y-4">
      {apptsQuery.isError && (
        <ErrorBanner
          message={apptsQuery.error instanceof Error ? apptsQuery.error.message : "Failed to load appointments."}
        />
      )}
      <Card
        title={`Appointments & Callbacks (${apptsQuery.data?.meta.total ?? 0})`}
        subtitle="UTC-persisted records displayed alongside customer & agency IANA timezones"
      >
        {apptsQuery.isLoading ? (
          <LoadingRows count={4} />
        ) : (apptsQuery.data?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No appointments scheduled"
            description="Confirmed callbacks appear here after a successful backend scheduling transaction."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#E4E7EC] text-xs font-medium text-[#667085]">
                <tr>
                  <th className="py-2 pr-4">Scheduled</th>
                  <th className="py-2 pr-4">Customer TZ</th>
                  <th className="py-2 pr-4">Agency TZ</th>
                  <th className="py-2 pr-4">Resource</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E4E7EC]">
                {apptsQuery.data!.items.map((a) => (
                  <tr key={a.id}>
                    <td className="py-2.5 pr-4 font-medium">{formatDateTime(a.scheduled_at)}</td>
                    <td className="py-2.5 pr-4 text-[#667085]">{a.timezone}</td>
                    <td className="py-2.5 pr-4 text-[#667085]">{a.agency_timezone}</td>
                    <td className="py-2.5 pr-4">{a.resource_id}</td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge label={a.status} />
                    </td>
                    <td className="py-2.5">
                      {a.status !== "canceled" && (
                        <button
                          type="button"
                          onClick={() => {
                            if (window.confirm("Cancel this appointment?")) cancelMutation.mutate(a.id);
                          }}
                          className="rounded-md border border-red-200 px-2.5 py-1 text-xs font-medium text-red-700 hover:bg-red-50"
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
