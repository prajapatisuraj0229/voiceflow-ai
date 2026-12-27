import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  LayoutDashboard,
  Users,
  MessageSquare,
  Phone,
  Calendar,
  Repeat,
  Building2,
  Webhook,
  Sparkles,
  UserCheck,
  FlaskConical,
  Settings,
  Menu,
  X,
  PanelLeftClose,
  PanelLeftOpen,
} from "lucide-react";
import { apiRequest } from "@/lib/api-client";
import type { SettingsStatus } from "@/types/api";
import { StatusBadge } from "@/components/ui/primitives";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/leads", label: "Leads", icon: Users },
  { to: "/conversations", label: "Conversations", icon: MessageSquare },
  { to: "/calls", label: "Calls", icon: Phone },
  { to: "/appointments", label: "Appointments", icon: Calendar },
  { to: "/follow-ups", label: "Follow-ups", icon: Repeat },
  { to: "/crm", label: "CRM", icon: Building2 },
  { to: "/webhooks", label: "Webhook Monitor", icon: Webhook },
  { to: "/ai-activity", label: "AI Activity", icon: Sparkles },
  { to: "/handoffs", label: "Handoffs", icon: UserCheck },
  { to: "/playground", label: "Demo Playground", icon: FlaskConical },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();

  const settingsQuery = useQuery({
    queryKey: ["settings-status"],
    queryFn: () => apiRequest<SettingsStatus>("/api/v1/settings/status"),
    retry: false,
    staleTime: 60_000,
  });

  const activeItem =
    NAV_ITEMS.find((item) =>
      item.end ? location.pathname === item.to : location.pathname.startsWith(item.to),
    ) ?? NAV_ITEMS[0];

  const isDemo = settingsQuery.data?.demo_mode ?? true;

  const renderNav = (onNavigate?: () => void) => (
    <nav aria-label="Primary navigation" className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
      {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          onClick={onNavigate}
          title={collapsed ? label : undefined}
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
              isActive
                ? "bg-[#4F46E5] text-white"
                : "text-slate-300 hover:bg-white/10 hover:text-white"
            }`
          }
        >
          <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
          {!collapsed && <span className="truncate">{label}</span>}
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-[#F5F7FB]">
      {/* Desktop sidebar */}
      <aside
        className={`hidden shrink-0 flex-col bg-[#101828] text-white transition-all md:flex ${
          collapsed ? "w-16" : "w-60"
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-white/10 px-4">
          {!collapsed && (
            <span className="text-sm font-semibold tracking-tight text-white">VoiceFlow AI</span>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="rounded-md p-1 text-slate-400 hover:bg-white/10 hover:text-white"
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </button>
        </div>
        {renderNav()}
      </aside>

      {/* Mobile navigation drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div
            className="fixed inset-0 bg-black/50"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative flex w-64 flex-col bg-[#101828] text-white shadow-xl">
            <div className="flex h-14 items-center justify-between border-b border-white/10 px-4">
              <span className="text-sm font-semibold">VoiceFlow AI</span>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Close navigation menu"
                className="rounded-md p-1 text-slate-400 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {renderNav(() => setMobileOpen(false))}
          </aside>
        </div>
      )}

      {/* Main area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-[#E4E7EC] bg-white px-4 md:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-md p-1.5 text-[#667085] hover:bg-slate-100 md:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <h1 className="text-base font-semibold text-[#101828]">{activeItem.label}</h1>
          </div>

          <div className="flex items-center gap-2">
            {settingsQuery.isError ? (
              <StatusBadge label="backend offline" tone="error" />
            ) : (
              <StatusBadge
                label={isDemo ? "demo mode" : "live mode"}
                tone={isDemo ? "indigo" : "warning"}
              />
            )}
          </div>
        </header>

        <main className="flex-1 p-4 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
