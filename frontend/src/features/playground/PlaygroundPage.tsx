import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api-client";
import { Card, ErrorBanner, StatusBadge } from "@/components/ui/primitives";

interface DemoSmsResponse {
  simulated: boolean;
  webhook_event_id: string;
  is_duplicate: boolean;
  message_id: string | null;
  job_id: string | null;
}

export function PlaygroundPage() {
  const qc = useQueryClient();
  const [messageSid, setMessageSid] = useState("SM_DEMO_UI_001");
  const [fromNumber, setFromNumber] = useState("+14155550191");
  const [body, setBody] = useState("I need auto insurance for a new car.");
  const [deliveryCount, setDeliveryCount] = useState(10);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [summary, setSummary] = useState<{
    submitted: number;
    uniqueAccepted: number;
    duplicates: number;
    webhookEventId: string;
  } | null>(null);

  const runDuplicateDemo = async () => {
    setRunning(true);
    setError(null);
    setSummary(null);
    try {
      const requests = Array.from({ length: deliveryCount }, () =>
        apiRequest<DemoSmsResponse>("/api/v1/demo/inbound-sms", {
          method: "POST",
          body: JSON.stringify({
            message_sid: messageSid.trim(),
            from_number: fromNumber.trim(),
            body: body.trim(),
          }),
        }),
      );
      const results = await Promise.all(requests);
      const uniqueAccepted = results.filter((r) => !r.is_duplicate).length;
      const duplicates = results.filter((r) => r.is_duplicate).length;
      setSummary({
        submitted: results.length,
        uniqueAccepted,
        duplicates,
        webhookEventId: results[0]?.webhook_event_id ?? "",
      });
      qc.invalidateQueries({ queryKey: ["webhook-events"] });
      qc.invalidateQueries({ queryKey: ["telephony-health"] });
      qc.invalidateQueries({ queryKey: ["outbox-jobs"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo execution failed.");
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-4">
      <Card
        title="Demo Playground — Duplicate SMS Webhook Prevention"
        subtitle="Calls real backend /api/v1/demo/inbound-sms concurrently using the simulated mock provider. No paid API calls are made."
        action={<StatusBadge label="simulated demo" tone="indigo" />}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="demo-sid" className="block text-xs font-medium text-[#667085]">
              Synthetic MessageSid
            </label>
            <input
              id="demo-sid"
              value={messageSid}
              onChange={(e) => setMessageSid(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#E4E7EC] px-3 py-2 font-mono text-sm"
            />
          </div>
          <div>
            <label htmlFor="demo-from" className="block text-xs font-medium text-[#667085]">
              Synthetic Phone (E.164)
            </label>
            <input
              id="demo-from"
              value={fromNumber}
              onChange={(e) => setFromNumber(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#E4E7EC] px-3 py-2 text-sm"
            />
          </div>
          <div className="sm:col-span-2">
            <label htmlFor="demo-body" className="block text-xs font-medium text-[#667085]">
              Message body
            </label>
            <input
              id="demo-body"
              value={body}
              onChange={(e) => setBody(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[#E4E7EC] px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="demo-count" className="block text-xs font-medium text-[#667085]">
              Concurrent deliveries (1–20)
            </label>
            <input
              id="demo-count"
              type="number"
              min={1}
              max={20}
              value={deliveryCount}
              onChange={(e) =>
                setDeliveryCount(Math.max(1, Math.min(20, Number(e.target.value) || 1)))
              }
              className="mt-1 w-32 rounded-lg border border-[#E4E7EC] px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div className="mt-4">
          <button
            type="button"
            disabled={running}
            onClick={runDuplicateDemo}
            className="rounded-lg bg-[#4F46E5] px-4 py-2 text-sm font-medium text-white hover:bg-[#4338CA] disabled:opacity-60"
          >
            {running ? "Submitting concurrent events..." : "Run Duplicate Webhook Demo"}
          </button>
        </div>

        {error && (
          <div className="mt-4">
            <ErrorBanner message={error} />
          </div>
        )}

        {summary && (
          <div className="mt-4 grid grid-cols-1 gap-3 rounded-lg border border-green-200 bg-green-50 p-4 text-sm sm:grid-cols-3">
            <div>
              <div className="text-xs text-green-800">Submitted</div>
              <div className="text-xl font-semibold text-green-900">{summary.submitted}</div>
            </div>
            <div>
              <div className="text-xs text-green-800">Unique Accepted</div>
              <div className="text-xl font-semibold text-green-900">{summary.uniqueAccepted}</div>
            </div>
            <div>
              <div className="text-xs text-green-800">Duplicates Retained</div>
              <div className="text-xl font-semibold text-green-900">{summary.duplicates}</div>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
