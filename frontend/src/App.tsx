import { AppShell } from "./components/layout/AppShell";
import { ToastProvider } from "./components/ui";
import { AnalyticsView } from "./components/views/AnalyticsView";
import { DashboardView } from "./components/views/DashboardView";
import { NotificationsView } from "./components/views/NotificationsView";
import { SettingsView } from "./components/views/SettingsView";

export default function App() {
  return (
    <ToastProvider>
      <AppShell>
        {({ activeTab, telemetry, onOpenRoi }) => {
          switch (activeTab) {
            case "dashboard":
              return (
                <DashboardView telemetry={telemetry} onOpenRoi={onOpenRoi} />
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
