import { useQuery } from "@tanstack/react-query";
import {
  Users,
  CheckCircle2,
  Phone,
  MessageSquare,
  Calendar,
  CopyCheck,
  AlertTriangle,
  Building2,
} from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { apiRequest } from "@/lib/api-client";
import type {
  AiMetrics,
  CallRecord,
  Lead,
  PaginatedResponse,
  TelephonyHealth,
  WorkflowStatus,
} from "@/types/api";
import { Card, ErrorBanner, KpiCard, LoadingRows, StatusBadge } from "@/components/ui/primitives";

export function OverviewPage() {
  const leadsQuery = useQuery({
    queryKey: ["leads", { limit: 100, offset: 0 }],
    queryFn: () => apiRequest<PaginatedResponse<Lead>>("/api/v1/leads?limit=100&offset=0"),
  });
  const callsQuery = useQuery({
    queryKey: ["calls", { limit: 100, offset: 0 }],
    queryFn: () => apiRequest<PaginatedResponse<CallRecord>>("/api/v1/calls?limit=100&offset=0"),
  });
  const workflowsQuery = useQuery({
    queryKey: ["workflows-status"],
    queryFn: () => apiRequest<WorkflowStatus>("/api/v1/workflows/status"),
  });
  const telephonyQuery = useQuery({
    queryKey: ["telephony-health"],
    queryFn: () => apiRequest<TelephonyHealth>("/api/v1/telephony/health"),
  });
  const aiQuery = useQuery({
    queryKey: ["ai-metrics"],
    queryFn: () => apiRequest<AiMetrics>("/api/v1/ai/metrics"),
  });

  const anyError =
    leadsQuery.error || workflowsQuery.error || telephonyQuery.error || aiQuery.error;

  const isLoading =
    leadsQuery.isLoading ||
    workflowsQuery.isLoading ||
    telephonyQuery.isLoading ||
    aiQuery.isLoading;

  if (anyError) {
    return (
      <div className="space-y-4">
        <ErrorBanner
          message={
            anyError instanceof Error
              ? anyError.message
              : "Unable to load live dashboard metrics from backend."
          }
        />
        <Card
          title="Connection Status"
          subtitle="Start PostgreSQL and apply Alembic migrations to populate real operational metrics."
        >
          <p className="text-xs text-[#667085]">
            Run <code>docker compose up -d postgres</code>, then{" "}
            <code>alembic upgrade head</code> and <code>python -m app.db.seed</code>. No synthetic
            or fabricated trend numbers are displayed while the database is unavailable.
          </p>
        </Card>
      </div>
    );
  }

  if (isLoading) {
    return <LoadingRows count={6} />;
  }

  const wf = workflowsQuery.data!;
  const tel = telephonyQuery.data!;
  const ai = aiQuery.data!;
  const totalLeads = leadsQuery.data?.meta.total ?? 0;
  const totalCalls = callsQuery.data?.meta.total ?? 0;

  const workflowChartData = [
    { name: "Pending Jobs", count: tel.jobs.pending },
    { name: "Completed Jobs", count: tel.jobs.completed },
    { name: "Failed Jobs", count: tel.jobs.failed_or_dead_letter },
    { name: "Uncertain", count: tel.uncertain_outcomes.total },
  ];

  const crmChartData = [
    { name: "Synced", count: wf.crm_sync_synced },
    { name: "Pending", count: wf.crm_sync_pending },
    { name: "Failed", count: wf.crm_sync_failed },
    { name: "Handoffs", count: wf.pending_handoffs },
  ];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Total Leads"
          value={totalLeads}
          icon={<Users className="h-4 w-4" />}
        />
        <KpiCard
          label="Qualified Leads"
          value={wf.qualified_leads}
          icon={<CheckCircle2 className="h-4 w-4" />}
        />
        <KpiCard
          label="Voice Calls"
          value={totalCalls}
          icon={<Phone className="h-4 w-4" />}
        />
        <KpiCard
          label="Confirmed Appointments"
          value={wf.confirmed_appointments}
          icon={<Calendar className="h-4 w-4" />}
        />
        <KpiCard
          label="AI Runs"
          value={ai.total_runs}
          hint={`${ai.simulated_runs} simulated · ${ai.live_runs} live`}
          icon={<MessageSquare className="h-4 w-4" />}
        />
        <KpiCard
          label="CRM Synced"
          value={wf.crm_sync_synced}
          hint={`${wf.crm_sync_failed} failed/conflict`}
          icon={<Building2 className="h-4 w-4" />}
        />
        <KpiCard
          label="Duplicate Webhooks"
          value={tel.webhook_events.duplicate_deliveries_observed}
          hint={`${tel.webhook_events.accepted_unique_events} unique accepted`}
          icon={<CopyCheck className="h-4 w-4" />}
        />
        <KpiCard
          label="Failed / Dead-Letter Jobs"
          value={tel.jobs.failed_or_dead_letter}
          hint={`${tel.jobs.pending} pending`}
          icon={<AlertTriangle className="h-4 w-4" />}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="Workflow Job Health" subtitle="Persisted PostgreSQL outbox job counts">
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={workflowChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E4E7EC" />
                <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#667085" }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#667085" }} />
                <Tooltip />
                <Bar dataKey="count" fill="#4F46E5" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card title="CRM & Handoff Status" subtitle="Real synchronization and escalation counts">
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={crmChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E4E7EC" />
                <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#667085" }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#667085" }} />
                <Tooltip />
                <Bar dataKey="count" fill="#2563EB" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <Card title="Integration Mode Summary" subtitle="Active runtime configuration">
        <div className="flex flex-wrap items-center gap-3 text-xs text-[#667085]">
          <StatusBadge label={`telephony: ${tel.provider}`} tone={tel.mode === "demo" ? "indigo" : "warning"} />
          <StatusBadge label={`llm: ${ai.llm_provider}`} tone={ai.llm_provider === "mock" ? "indigo" : "success"} />
          <StatusBadge label={`voice: ${ai.voice_provider}`} tone={ai.voice_provider === "mock" ? "indigo" : "success"} />
          <StatusBadge
            label={tel.live_outreach_enabled ? "live outreach enabled" : "live outreach disabled"}
            tone={tel.live_outreach_enabled ? "warning" : "neutral"}
          />
        </div>
      </Card>
    </div>
  );
}
