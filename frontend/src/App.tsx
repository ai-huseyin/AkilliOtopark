import { AppShell } from "./components/layout/AppShell";
import { ToastProvider } from "./components/ui";
import { SettingsView } from "./components/views/SettingsView";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { NotificationsPage } from "./pages/NotificationsPage";

export default function App() {
  return (
    <ToastProvider>
      <AppShell>
        {({
          activeTab,
          telemetry,
          lastNotification,
          onUnreadCountChange,
          onOpenRoi,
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
                <SettingsView telemetry={telemetry} onOpenRoi={onOpenRoi} />
              );
          }
        }}
      </AppShell>
    </ToastProvider>
  );
}
