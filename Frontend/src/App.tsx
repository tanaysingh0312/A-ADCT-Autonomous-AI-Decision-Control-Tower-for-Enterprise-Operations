import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { Toaster } from "@/components/ui/toaster";
import { TooltipProvider } from "@/components/ui/tooltip";
import { DashboardLayout } from "@/components/dashboard/DashboardLayout";
import OverviewPage from "@/pages/OverviewPage";
import TelemetryPage from "@/pages/TelemetryPage";
import AnomaliesPage from "@/pages/AnomaliesPage";
import AgentsPage from "@/pages/AgentsPage";
import DecisionsPage from "@/pages/DecisionsPage";
import ExecutionPage from "@/pages/ExecutionPage";
import AuditPage from "@/pages/AuditPage";
import SettingsPage from "@/pages/SettingsPage";
import NotFound from "@/pages/NotFound";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      staleTime: 1000,
    },
  },
});

const App = () => (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <Toaster />
      <Sonner />
      <BrowserRouter>
        <DashboardLayout>
          <Routes>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/telemetry" element={<TelemetryPage />} />
            <Route path="/anomalies" element={<AnomaliesPage />} />
            <Route path="/agents" element={<AgentsPage />} />
            <Route path="/decisions" element={<DecisionsPage />} />
            <Route path="/execution" element={<ExecutionPage />} />
            <Route path="/audit" element={<AuditPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </DashboardLayout>
      </BrowserRouter>
    </TooltipProvider>
  </QueryClientProvider>
);

export default App;
