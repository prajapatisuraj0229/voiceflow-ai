import React from "react";

type Tone = "neutral" | "success" | "warning" | "error" | "info" | "indigo";

const TONE_CLASSES: Record<Tone, string> = {
  neutral: "bg-slate-100 text-slate-700 border-slate-200",
  success: "bg-green-50 text-green-700 border-green-200",
  warning: "bg-amber-50 text-amber-800 border-amber-200",
  error: "bg-red-50 text-red-700 border-red-200",
  info: "bg-blue-50 text-blue-700 border-blue-200",
  indigo: "bg-indigo-50 text-indigo-700 border-indigo-200",
};

export function statusTone(status: string): Tone {
  const s = status.toLowerCase();
  if (
    ["qualified", "completed", "delivered", "synced", "confirmed", "ok", "ready", "active", "processed"].includes(s)
  ) {
    return "success";
  }
  if (["pending", "queued", "ringing", "in_progress", "in_review", "paused", "requested", "information_required", "leased"].includes(s)) {
    return "warning";
  }
  if (["failed", "dead_letter", "undelivered", "opted_out", "conflict", "canceled", "delivery_unknown", "error"].includes(s)) {
    return "error";
  }
  if (["simulated", "demo", "mock"].includes(s)) {
    return "indigo";
  }
  return "neutral";
}

export function StatusBadge({ label, tone }: { label: string; tone?: Tone }) {
  const resolved = tone ?? statusTone(label);
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap ${TONE_CLASSES[resolved]}`}
    >
      {label.replace(/_/g, " ")}
    </span>
  );
}

export function Card({
  title,
  subtitle,
  action,
  children,
  className = "",
}: {
  title?: string;
  subtitle?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`rounded-xl border border-[#E4E7EC] bg-white p-5 ${className}`}
    >
      {(title || action) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
          <div>
            {title && <h2 className="text-sm font-semibold text-[#101828]">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-[#667085]">{subtitle}</p>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function KpiCard({
  label,
  value,
  hint,
  icon,
}: {
  label: string;
  value: string | number;
  hint?: string;
  icon?: React.ReactNode;
}) {
  return (
    <div className="rounded-xl border border-[#E4E7EC] bg-white p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-[#667085]">{label}</span>
        {icon && <span className="text-[#667085]">{icon}</span>}
      </div>
      <div className="mt-2 text-2xl font-semibold tracking-tight text-[#101828]">{value}</div>
      {hint && <p className="mt-1 text-xs text-[#667085]">{hint}</p>}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#E4E7EC] bg-white px-6 py-10 text-center">
      <h3 className="text-sm font-semibold text-[#101828]">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-[#667085]">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
    >
      {message}
    </div>
  );
}

export function LoadingRows({ count = 4 }: { count?: number }) {
  return (
    <div className="space-y-2.5" aria-busy="true" aria-label="Loading">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="h-9 animate-pulse rounded-lg bg-slate-100" />
      ))}
    </div>
  );
}
