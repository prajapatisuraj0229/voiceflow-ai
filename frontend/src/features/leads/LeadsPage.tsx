import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api-client";
import { formatDateTime, humanizeLabel, maskPhoneNumber } from "@/lib/formatters";
import type { Lead, PaginatedResponse } from "@/types/api";
import {
  Card,
  EmptyState,
  ErrorBanner,
  LoadingRows,
  StatusBadge,
} from "@/components/ui/primitives";

const CATEGORIES = ["auto", "home", "life", "health", "commercial", "umbrella", "renters", "other"];

export function LeadsPage() {
  const qc = useQueryClient();
  const [categoryFilter, setCategoryFilter] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [selectedLead, setSelectedLead] = useState<Lead | null>(null);
  const [fullName, setFullName] = useState("");
  const [phoneNumber, setPhoneNumber] = useState("+141555501");
  const [email, setEmail] = useState("");
  const [category, setCategory] = useState("auto");
  const [consent, setConsent] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const queryStr = categoryFilter ? `?insurance_category=${categoryFilter}&limit=50` : "?limit=50";
  const leadsQuery = useQuery({
    queryKey: ["leads", categoryFilter],
    queryFn: () => apiRequest<PaginatedResponse<Lead>>(`/api/v1/leads${queryStr}`),
  });

  const activityQuery = useQuery({
    queryKey: ["lead-activity", selectedLead?.id],
    queryFn: () =>
      apiRequest<PaginatedResponse<{ id: string; event_type: string; description: string; created_at: string }>>(
        `/api/v1/leads/${selectedLead!.id}/activity`,
      ),
    enabled: Boolean(selectedLead),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<Lead>("/api/v1/leads", {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName.trim(),
          phone_number: phoneNumber.trim(),
          email: email.trim() || null,
          insurance_category: category,
          outreach_consent: consent,
          consent_source: consent ? "dashboard_manual" : null,
        }),
      }),
    onSuccess: () => {
      setShowCreate(false);
      setFullName("");
      setEmail("");
      setFormError(null);
      qc.invalidateQueries({ queryKey: ["leads"] });
    },
    onError: (err) => setFormError(err instanceof Error ? err.message : "Failed to create lead."),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!fullName.trim()) {
      setFormError("Full name is required.");
      return;
    }
    createMutation.mutate();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <label htmlFor="cat-filter" className="text-xs font-medium text-[#667085]">
            Category
          </label>
          <select
            id="cat-filter"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-lg border border-[#E4E7EC] bg-white px-3 py-1.5 text-sm"
          >
            <option value="">All categories</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {humanizeLabel(c)}
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate((v) => !v)}
          className="rounded-lg bg-[#4F46E5] px-4 py-2 text-sm font-medium text-white hover:bg-[#4338CA]"
        >
          {showCreate ? "Close form" : "New Lead"}
        </button>
      </div>

      {showCreate && (
        <Card title="Create Lead" subtitle="Synthetic or authorized leads only">
          <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="lead-name" className="block text-xs font-medium text-[#667085]">
                Full name
              </label>
              <input
                id="lead-name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
                className="mt-1 w-full rounded-lg border border-[#E4E7EC] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="lead-phone" className="block text-xs font-medium text-[#667085]">
                Phone (E.164)
              </label>
              <input
                id="lead-phone"
                value={phoneNumber}
                onChange={(e) => setPhoneNumber(e.target.value)}
                required
                className="mt-1 w-full rounded-lg border border-[#E4E7EC] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="lead-email" className="block text-xs font-medium text-[#667085]">
                Email (optional)
              </label>
              <input
                id="lead-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#E4E7EC] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="lead-category" className="block text-xs font-medium text-[#667085]">
                Insurance category
              </label>
              <select
                id="lead-category"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#E4E7EC] px-3 py-2 text-sm"
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {humanizeLabel(c)}
                  </option>
                ))}
              </select>
            </div>
            <label className="flex items-center gap-2 text-xs text-[#101828] sm:col-span-2">
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
              />
              Verified outreach consent recorded
            </label>
            {formError && (
              <div className="sm:col-span-2">
                <ErrorBanner message={formError} />
              </div>
            )}
            <div className="sm:col-span-2">
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="rounded-lg bg-[#4F46E5] px-4 py-2 text-sm font-medium text-white hover:bg-[#4338CA] disabled:opacity-60"
              >
                {createMutation.isPending ? "Saving..." : "Save Lead"}
              </button>
            </div>
          </form>
        </Card>
      )}

      {leadsQuery.isError && (
        <ErrorBanner
          message={leadsQuery.error instanceof Error ? leadsQuery.error.message : "Failed to load leads."}
        />
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <Card title={`Leads (${leadsQuery.data?.meta.total ?? 0})`}>
            {leadsQuery.isLoading ? (
              <LoadingRows count={5} />
            ) : (leadsQuery.data?.items.length ?? 0) === 0 ? (
              <EmptyState
                title="No leads found"
                description="Create a synthetic lead or run the Demo Playground to populate records."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-[#E4E7EC] text-xs font-medium text-[#667085]">
                    <tr>
                      <th className="py-2 pr-4">Name</th>
                      <th className="py-2 pr-4">Phone</th>
                      <th className="py-2 pr-4">Category</th>
                      <th className="py-2 pr-4">Status</th>
                      <th className="py-2">Consent</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E4E7EC]">
                    {leadsQuery.data!.items.map((lead) => (
                      <tr
                        key={lead.id}
                        onClick={() => setSelectedLead(lead)}
                        className={`cursor-pointer hover:bg-slate-50 ${
                          selectedLead?.id === lead.id ? "bg-indigo-50/50" : ""
                        }`}
                      >
                        <td className="py-2.5 pr-4 font-medium text-[#101828]">{lead.full_name}</td>
                        <td className="py-2.5 pr-4 text-[#667085]">
                          {maskPhoneNumber(lead.phone_number)}
                        </td>
                        <td className="py-2.5 pr-4">{humanizeLabel(lead.insurance_category)}</td>
                        <td className="py-2.5 pr-4">
                          <StatusBadge label={lead.lead_status} />
                        </td>
                        <td className="py-2.5">
                          <StatusBadge
                            label={lead.opted_out ? "opted_out" : lead.outreach_consent ? "consented" : "none"}
                            tone={lead.opted_out ? "error" : lead.outreach_consent ? "success" : "neutral"}
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>

        <Card title="Lead Details" subtitle={selectedLead ? selectedLead.full_name : "Select a lead"}>
          {!selectedLead ? (
            <p className="text-xs text-[#667085]">Click any row in the table to inspect details and activity.</p>
          ) : (
            <div className="space-y-4 text-xs">
              <dl className="space-y-1.5">
                <div className="flex justify-between">
                  <dt className="text-[#667085]">Phone</dt>
                  <dd className="font-medium">{maskPhoneNumber(selectedLead.phone_number)}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[#667085]">Timezone</dt>
                  <dd>{selectedLead.timezone}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[#667085]">Qualification</dt>
                  <dd>
                    <StatusBadge label={selectedLead.qualification_status} />
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-[#667085]">Created</dt>
                  <dd>{formatDateTime(selectedLead.created_at)}</dd>
                </div>
              </dl>
              <div>
                <h3 className="mb-2 font-semibold text-[#101828]">Activity Timeline</h3>
                {activityQuery.isLoading ? (
                  <LoadingRows count={2} />
                ) : (activityQuery.data?.items.length ?? 0) === 0 ? (
                  <p className="text-[#667085]">No recorded activity events yet.</p>
                ) : (
                  <ul className="space-y-2">
                    {activityQuery.data!.items.map((ev) => (
                      <li key={ev.id} className="rounded-lg border border-[#E4E7EC] p-2">
                        <div className="font-medium text-[#101828]">{ev.event_type}</div>
                        <div className="text-[#667085]">{ev.description}</div>
                        <div className="mt-1 text-[11px] text-slate-400">
                          {formatDateTime(ev.created_at)}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
