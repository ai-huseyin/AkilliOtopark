import { AppShell } from "./components/layout/AppShell";
import { ToastProvider } from "./components/ui";
import { AnalyticsView } from "./components/views/AnalyticsView";
import { NotificationsView } from "./components/views/NotificationsView";
import { SettingsView } from "./components/views/SettingsView";
import { DashboardPage } from "./pages/DashboardPage";

export default function App() {
  return (
    <ToastProvider>
      <AppShell>
        {({ activeTab, telemetry, onOpenRoi }) => {
          switch (activeTab) {
            case "dashboard":
              return (
                <DashboardPage telemetry={telemetry} onOpenRoi={onOpenRoi} />
              );
            case "analytics":
              return <AnalyticsView />;
            case "notifications":
              return <NotificationsView />;
            case "settings":
              return (
                <SettingsView telemetry={telemetry} onOpenRoi={onOpenRoi} />
              );
          }
        }}
      </AppShell>
    </ToastProvider>
  );
}
