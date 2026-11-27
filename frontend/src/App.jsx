import { Route, Routes } from "react-router-dom";
import Layout from "./Layout";
import AnomaliesListPage from "./pages/AnomaliesListPage";
import CampaignsPage from "./pages/CampaignsPage";
import CaseChatPage from "./pages/CaseChatPage";
import DraftsPage from "./pages/DraftsPage";
import IncidentsListPage from "./pages/IncidentsListPage";
import SettingsPage from "./pages/SettingsPage";
import StatusPage from "./pages/StatusPage";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Layout />}>
        <Route index element={<IncidentsListPage />} />
        <Route path="incidents/:id" element={<CaseChatPage caseType="incident" />} />
        <Route path="anomalies" element={<AnomaliesListPage />} />
        <Route path="anomalies/:id" element={<CaseChatPage caseType="anomaly" />} />
        <Route path="drafts" element={<DraftsPage />} />
        <Route path="campaigns" element={<CampaignsPage />} />
        <Route path="status" element={<StatusPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
    </Routes>
  );
}
