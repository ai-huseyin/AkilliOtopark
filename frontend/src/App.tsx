import { AppShell } from "./components/layout/AppShell";
import { ToastProvider } from "./components/ui";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { SettingsPage } from "./pages/SettingsPage";

export default function App() {
  return (
    <ToastProvider>
      <AppShell>
        {({
          activeTab,
          telemetry,
          wsStatus,
          lastNotification,
          onUnreadCountChange,
          onOpenRoi,
          onRefreshTelemetry,
        }) => {
          switch (activeTab) {
            case "dashboard":
              return (
                <DashboardPage telemetry={telemetry} onOpenRoi={onOpenRoi} />
              );
            case "analytics":
              return <AnalyticsPage />;
            case "notifications":
              return (
                <NotificationsPage
                  lastNotification={lastNotification}
                  onUnreadCountChange={onUnreadCountChange}
                />
              );
            case "settings":
              return (
                <SettingsPage
                  telemetry={telemetry}
                  wsStatus={wsStatus}
                  onOpenRoi={onOpenRoi}
                  onRefreshTelemetry={onRefreshTelemetry}
                />
              );
          }
        }}
      </AppShell>
    </ToastProvider>
  );
}
