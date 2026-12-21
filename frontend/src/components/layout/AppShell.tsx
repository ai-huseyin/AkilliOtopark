import React, { useCallback, useEffect, useState } from "react";
import { useTelemetrySocket } from "../../hooks/useTelemetrySocket";
import { apiClient } from "../../services/apiClient";
import type { NotificationItem, NotificationLevel } from "../../types/notifications";
import type { DashboardStateOut, NavTabId } from "../../types/telemetry";
import { RoiCalibrationModal } from "../roi/RoiCalibrationModal";
import { ErrorState, useToast, type ToastType } from "../ui";
import { BottomNav } from "./BottomNav";
import { SidebarNav } from "./SidebarNav";
import { TopTelemetryBar } from "./TopTelemetryBar";

function levelToToastType(level: NotificationLevel): ToastType {
  if (level === "CRITICAL") return "error";
  if (level === "WARNING") return "warning";
  return "info";
}

export interface AppShellRenderProps {
  activeTab: NavTabId;
  telemetry: DashboardStateOut | null;
  wsStatus: ReturnType<typeof useTelemetrySocket>["wsStatus"];
  unreadCount: number;
  lastNotification: NotificationItem | null;
  onUnreadCountChange: (count: number) => void;
  onOpenRoi: () => void;
  onRefreshTelemetry: () => Promise<void>;
}

export interface AppShellProps {
  children: (props: AppShellRenderProps) => React.ReactNode;
}

export const AppShell: React.FC<AppShellProps> = ({ children }) => {
  const [activeTab, setActiveTab] = useState<NavTabId>("dashboard");
  const [roiModalOpen, setRoiModalOpen] = useState(false);
  const [demoToggling, setDemoToggling] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const [lastNotification, setLastNotification] =
    useState<NotificationItem | null>(null);

  const { showToast } = useToast();

  const handleIncomingNotification = useCallback(
    (notification: NotificationItem) => {
      setLastNotification(notification);
      if (!notification.is_read) {
        setUnreadCount((prev) => prev + 1);
      }
      showToast(
        notification.message,
        levelToToastType(notification.level),
        notification.title
      );
    },
    [showToast]
  );

  const { telemetry, wsStatus, error, reconnect, refreshNow } =
    useTelemetrySocket({ onNotification: handleIncomingNotification });

  useEffect(() => {
    if (typeof telemetry?.unread_notifications === "number") {
      setUnreadCount(telemetry.unread_notifications);
    }
  }, [telemetry?.unread_notifications]);

  const handleToggleDemo = useCallback(async () => {
    const nextEnabled = !(telemetry?.demo_mode ?? false);
    setDemoToggling(true);
    try {
      const res = await apiClient.toggleDemoMode(nextEnabled);
      showToast(
        res.message ||
          (res.demo_mode ? "Demo Modu etkinleştirildi." : "Demo Modu kapatıldı."),
        "success",
        "Sistem Modu"
      );
      await refreshNow();
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Demo Modu değiştirilemedi.",
        "error",
        "Yetki veya Bağlantı Hatası"
      );
    } finally {
      setDemoToggling(false);
    }
  }, [refreshNow, showToast, telemetry?.demo_mode]);

  // Global keyboard shortcuts: 1-4 switch tabs, Shift+R opens ROI calibration
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const isInput =
        target?.tagName === "INPUT" ||
        target?.tagName === "TEXTAREA" ||
        target?.tagName === "SELECT" ||
        target?.isContentEditable;
      if (isInput || event.ctrlKey || event.metaKey || event.altKey) {
        return;
      }

      if (event.key === "1") setActiveTab("dashboard");
      else if (event.key === "2") setActiveTab("analytics");
      else if (event.key === "3") setActiveTab("notifications");
      else if (event.key === "4") setActiveTab("settings");
      else if (event.key === "R" && event.shiftKey) {
        event.preventDefault();
        setRoiModalOpen(true);
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  return (
    <div className="flex min-h-screen flex-col bg-[#0B0F14] text-[#F3F4F6]">
      <TopTelemetryBar
        telemetry={telemetry}
        wsStatus={wsStatus}
        demoToggling={demoToggling}
        onToggleDemo={handleToggleDemo}
        onOpenRoi={() => setRoiModalOpen(true)}
      />

      <div className="flex flex-1">
        <SidebarNav
          activeTab={activeTab}
          onSelectTab={setActiveTab}
          unreadCount={unreadCount}
          telemetry={telemetry}
        />

        <main
          id="main-content"
          className="min-w-0 flex-1 px-3 py-4 pb-20 sm:px-5 sm:py-5 md:pb-6"
        >
          <div className="mx-auto max-w-[1440px] space-y-4">
            {error && !telemetry && (
              <ErrorState
                title="Telemetri Sunucusuna Erişilemiyor"
                message={error}
                onRetry={reconnect}
              />
            )}
            {children({
              activeTab,
              telemetry,
              wsStatus,
              unreadCount,
              lastNotification,
              onUnreadCountChange: setUnreadCount,
              onOpenRoi: () => setRoiModalOpen(true),
              onRefreshTelemetry: refreshNow,
            })}
          </div>
        </main>
      </div>

      <BottomNav
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        unreadCount={unreadCount}
      />

      <RoiCalibrationModal
        isOpen={roiModalOpen}
        onClose={() => setRoiModalOpen(false)}
        onSaved={() => {
          showToast("ROI poligonları kaydedildi.", "success", "Kalibrasyon");
          void refreshNow();
        }}
      />
    </div>
  );
};
