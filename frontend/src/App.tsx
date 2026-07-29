import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { useEffect } from "react";
import { useAuthStore } from "./store/auth";
import PrivateRoute from "./components/layout/PrivateRoute";
import AppLayout from "./components/layout/AppLayout";
import LoginPage from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";
import DashboardPage from "./pages/DashboardPage";
import HostsPage from "./pages/HostsPage";
import DevicesPage from "./pages/DevicesPage";
import TestbedsPage from "./pages/TestbedsPage";
import TestbedDetailPage from "./pages/TestbedDetailPage";
import ContainersPage from "./pages/ContainersPage";
import SonicStreamPage from "./pages/SonicStreamPage";
import AutomationPage from "./pages/AutomationPage";
import BugsPage from "./pages/BugsPage";
import TestPage from "./pages/TestPage";
import TopologyPage from "./pages/TopologyPage";
import FileSyncPage from "./pages/FileSyncPage";
import GitRepoPage from "./pages/GitRepoPage";
import SettingsPage from "./pages/SettingsPage";
import FirewallAPIPage from "./pages/FirewallAPIPage";
import TestCasesPage from "./pages/TestCasesPage";
import TestRunsPage from "./pages/TestRunsPage";
import TestResultsPage from "./pages/TestResultsPage";

export default function App() {
  const { hydrate } = useAuthStore();

  useEffect(() => {
    hydrate();
  }, []);

  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route element={<PrivateRoute />}>
          <Route element={<AppLayout />}>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/hosts" element={<HostsPage />} />
            <Route path="/nodes" element={<DevicesPage />} />
            <Route path="/testbeds" element={<TestbedsPage />} />
            <Route path="/testbeds/:id" element={<TestbedDetailPage />} />
            <Route path="/containers" element={<ContainersPage />} />
            <Route path="/automation" element={<AutomationPage />} />
            <Route path="/bugs" element={<BugsPage />} />
            <Route path="/test" element={<TestPage />} />
            <Route path="/topology" element={<TopologyPage />} />
            <Route path="/filesync" element={<FileSyncPage />} />
            <Route path="/gitrepo" element={<GitRepoPage />} />
            <Route path="/firewall" element={<div className="p-6 text-white">防火墙 — Phase 3</div>} />
            <Route path="/fw-api" element={<FirewallAPIPage />} />
            <Route path="/harbor" element={<SonicStreamPage />} />
            <Route path="/test-cases" element={<TestCasesPage />} />
            <Route path="/test-runs" element={<TestRunsPage />} />
            <Route path="/test-results" element={<TestResultsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
