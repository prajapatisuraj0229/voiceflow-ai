import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api-client";
import { formatDateTime } from "@/lib/formatters";
import type { Conversation, Message, PaginatedResponse } from "@/types/api";
import {
  Card,
  EmptyState,
  ErrorBanner,
  LoadingRows,
  StatusBadge,
} from "@/components/ui/primitives";

export function ConversationsPage() {
  const qc = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [replyText, setReplyText] = useState("");
  const [sendError, setSendError] = useState<string | null>(null);

  const convsQuery = useQuery({
    queryKey: ["conversations"],
    queryFn: () => apiRequest<PaginatedResponse<Conversation>>("/api/v1/conversations?limit=50"),
  });

  const selected = convsQuery.data?.items.find((c) => c.id === selectedId) ?? convsQuery.data?.items[0];

  const messagesQuery = useQuery({
    queryKey: ["conversation-messages", selected?.id],
    queryFn: () =>
      apiRequest<PaginatedResponse<Message>>(`/api/v1/conversations/${selected!.id}/messages`),
    enabled: Boolean(selected),
  });

  const sendMutation = useMutation({
    mutationFn: () =>
      apiRequest("/api/v1/messages/send", {
        method: "POST",
        body: JSON.stringify({ lead_id: selected!.lead_id, body: replyText.trim() }),
      }),
    onSuccess: () => {
      setReplyText("");
      setSendError(null);
      qc.invalidateQueries({ queryKey: ["conversation-messages", selected?.id] });
    },
    onError: (err) => setSendError(err instanceof Error ? err.message : "Failed to queue message."),
  });

  const handoffMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/api/v1/conversations/${selected!.id}/handoff`, {
        method: "POST",
        body: JSON.stringify({ reason: "operator_manual_handoff", priority: "normal" }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["conversations"] }),
  });

  const resumeMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/api/v1/conversations/${selected!.id}/resume`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["conversations"] }),
  });

  if (convsQuery.isError) {
    return <ErrorBanner message={convsQuery.error instanceof Error ? convsQuery.error.message : "Error"} />;
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      {/* List */}
      <Card title="Conversations" className="lg:col-span-3">
        {convsQuery.isLoading ? (
          <LoadingRows count={4} />
        ) : (convsQuery.data?.items.length ?? 0) === 0 ? (
          <EmptyState title="No conversations" description="Simulate an inbound SMS in Demo Playground." />
        ) : (
          <ul className="space-y-2">
            {convsQuery.data!.items.map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  onClick={() => setSelectedId(c.id)}
                  className={`w-full rounded-lg border p-3 text-left text-xs ${
                    selected?.id === c.id
                      ? "border-[#4F46E5] bg-indigo-50/60"
                      : "border-[#E4E7EC] hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold uppercase text-[#101828]">{c.channel}</span>
                    <StatusBadge label={c.human_controlled ? "human" : "ai"} tone={c.human_controlled ? "warning" : "indigo"} />
                  </div>
                  <div className="mt-1 truncate text-[#667085]">{c.state.replace(/_/g, " ")}</div>
                  <div className="mt-1 text-[11px] text-slate-400">{formatDateTime(c.updated_at)}</div>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {/* Thread */}
      <Card title="Message Thread" className="lg:col-span-6">
        {!selected ? (
          <p className="text-xs text-[#667085]">Select a conversation to view messages.</p>
        ) : (
          <div className="flex flex-col gap-4">
            <div className="max-h-96 space-y-2.5 overflow-y-auto pr-1">
              {messagesQuery.isLoading ? (
                <LoadingRows count={3} />
              ) : (messagesQuery.data?.items.length ?? 0) === 0 ? (
                <p className="text-xs text-[#667085]">No messages recorded in this thread yet.</p>
              ) : (
                messagesQuery.data!.items.map((m) => (
                  <div
                    key={m.id}
                    className={`rounded-lg border p-3 text-sm ${
                      m.direction === "inbound"
                        ? "border-[#E4E7EC] bg-slate-50"
                        : "ml-6 border-indigo-200 bg-indigo-50/70"
                    }`}
                  >
                    <div className="mb-1 flex items-center justify-between gap-2 text-[11px] text-[#667085]">
                      <span className="font-medium">
                        {m.direction === "inbound" ? "Customer" : m.response_engine ?? "Outbound"}
                      </span>
                      <div className="flex items-center gap-1.5">
                        {m.is_simulated && <StatusBadge label="simulated" tone="indigo" />}
                        <StatusBadge label={m.delivery_status} />
                      </div>
                    </div>
                    <p className="whitespace-pre-wrap text-[#101828]">{m.content}</p>
                    <div className="mt-1 text-[11px] text-slate-400">{formatDateTime(m.created_at)}</div>
                  </div>
                ))
              )}
            </div>

            {sendError && <ErrorBanner message={sendError} />}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (replyText.trim()) sendMutation.mutate();
              }}
              className="flex gap-2"
            >
              <input
                value={replyText}
                onChange={(e) => setReplyText(e.target.value)}
                placeholder="Write an authorized reply..."
                aria-label="Reply message"
                className="flex-1 rounded-lg border border-[#E4E7EC] px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={sendMutation.isPending || !replyText.trim()}
                className="rounded-lg bg-[#4F46E5] px-4 py-2 text-sm font-medium text-white hover:bg-[#4338CA] disabled:opacity-60"
              >
                Queue Send
              </button>
            </form>
          </div>
        )}
      </Card>

      {/* Context */}
      <Card title="Context & Controls" className="lg:col-span-3">
        {!selected ? (
          <p className="text-xs text-[#667085]">No conversation selected.</p>
        ) : (
          <div className="space-y-4 text-xs">
            <div>
              <span className="text-[#667085]">State</span>
              <div className="mt-1">
                <StatusBadge label={selected.state} />
              </div>
            </div>
            <div>
              <span className="text-[#667085]">Extracted Attributes</span>
              <pre className="mt-1 overflow-x-auto rounded-lg bg-slate-50 p-2 text-[11px]">
                {JSON.stringify(selected.customer_attributes, null, 2)}
              </pre>
            </div>
            <div className="flex flex-col gap-2">
              {selected.human_controlled ? (
                <button
                  type="button"
                  onClick={() => resumeMutation.mutate()}
                  className="rounded-lg bg-[#4F46E5] px-3 py-2 font-medium text-white hover:bg-[#4338CA]"
                >
                  Resume Automated Handling
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => handoffMutation.mutate()}
                  className="rounded-lg border border-[#E4E7EC] px-3 py-2 font-medium text-[#101828] hover:bg-slate-50"
                >
                  Request Human Handoff
                </button>
              )}
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
