import { BrowserRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppLayout } from "@/layouts/AppLayout";
import { OverviewPage } from "@/features/dashboard/OverviewPage";
import { LeadsPage } from "@/features/leads/LeadsPage";
import { ConversationsPage } from "@/features/conversations/ConversationsPage";
import { CallsPage } from "@/features/calls/CallsPage";
import { AppointmentsPage } from "@/features/appointments/AppointmentsPage";
import { FollowUpsPage } from "@/features/followups/FollowUpsPage";
import { CrmPage } from "@/features/crm/CrmPage";
import { WebhooksPage } from "@/features/webhooks/WebhooksPage";
import { AiActivityPage } from "@/features/ai-activity/AiActivityPage";
import { HandoffsPage } from "@/features/handoffs/HandoffsPage";
import { PlaygroundPage } from "@/features/playground/PlaygroundPage";
import { SettingsPage } from "@/features/settings/SettingsPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<AppLayout />}>
            <Route index element={<OverviewPage />} />
            <Route path="/leads" element={<LeadsPage />} />
            <Route path="/conversations" element={<ConversationsPage />} />
            <Route path="/calls" element={<CallsPage />} />
            <Route path="/appointments" element={<AppointmentsPage />} />
            <Route path="/follow-ups" element={<FollowUpsPage />} />
            <Route path="/crm" element={<CrmPage />} />
            <Route path="/webhooks" element={<WebhooksPage />} />
            <Route path="/ai-activity" element={<AiActivityPage />} />
            <Route path="/handoffs" element={<HandoffsPage />} />
            <Route path="/playground" element={<PlaygroundPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
