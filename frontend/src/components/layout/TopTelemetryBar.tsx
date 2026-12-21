import React from "react";
import type { WsConnectionStatus } from "../../hooks/useTelemetrySocket";
import type { DashboardStateOut } from "../../types/telemetry";
import { Badge, Button } from "../ui";

export interface TopTelemetryBarProps {
  telemetry: DashboardStateOut | null;
  wsStatus: WsConnectionStatus;
  demoToggling: boolean;
  onToggleDemo: () => void;
  onOpenRoi: () => void;
}

export const TopTelemetryBar: React.FC<TopTelemetryBarProps> = ({
  telemetry,
  wsStatus,
  demoToggling,
  onToggleDemo,
  onOpenRoi,
}) => {
  const wsBadgeVariant =
    wsStatus === "connected"
      ? "success"
      : wsStatus === "connecting"
        ? "warning"
        : "danger";

  const wsLabel =
    wsStatus === "connected"
      ? "WS Canlı"
      : wsStatus === "connecting"
        ? "WS Bağlanıyor"
        : "WS Çevrimdışı";

  const cameraOk = telemetry?.camera_connected ?? false;
  const hardwareOk = telemetry?.hardware_connected ?? false;
  const demoEnabled = telemetry?.demo_mode ?? false;
  const freeCount = telemetry?.free_count ?? 0;
  const totalCapacity = telemetry?.total_capacity ?? 4;
  const fps = telemetry?.fps ?? 0;

  return (
    <header className="sticky top-0 z-30 border-b border-[#1F2937] bg-[#111827]">
      <div className="flex h-14 items-center justify-between gap-2 px-3 sm:px-5">
        {/* Left: SCADA Brand Mark */}
        <div className="flex min-w-0 items-center gap-2.5">
          <div
            aria-hidden="true"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded border border-[#38BDF8]/40 bg-[#38BDF8]/10 font-mono text-xs font-bold text-[#38BDF8]"
          >
            P4
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="truncate text-sm font-semibold tracking-tight text-[#F3F4F6]">
                AI-PARK
              </span>
              <span className="hidden rounded border border-[#1F2937] bg-[#161E2E] px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#9CA3AF] sm:inline-block">
                SCADA
              </span>
            </div>
            <p className="hidden truncate font-mono text-[11px] tabular-nums text-[#9CA3AF] lg:block">
              Boş: {freeCount}/{totalCapacity} · {fps.toFixed(1)} FPS
            </p>
          </div>
        </div>

        {/* Center: Live Connection Badges */}
        <div
          aria-label="Sistem bağlantı durumları"
          className="hidden items-center gap-2 md:flex"
        >
          <Badge variant={wsBadgeVariant} dot pulse={wsStatus === "connected"}>
            {wsLabel}
          </Badge>
          <Badge variant={cameraOk ? "success" : "warning"} dot>
            {cameraOk ? "Kamera Aktif" : "Kamera Bekliyor"}
          </Badge>
          <Badge variant={hardwareOk ? "info" : "neutral"} dot>
            {telemetry?.hardware_mode === "serial" ? "Arduino UNO" : "Simülatör"}
          </Badge>
        </div>

        {/* Right: Quick Actions */}
        <div className="flex shrink-0 items-center gap-2">
          <Button
            size="sm"
            variant={demoEnabled ? "success" : "secondary"}
            loading={demoToggling}
            onClick={onToggleDemo}
            aria-pressed={demoEnabled}
            aria-label="Demo modunu aç veya kapat"
            className="min-h-[36px]"
          >
            <span
              aria-hidden="true"
              className={[
                "h-2 w-2 rounded-full",
                demoEnabled ? "bg-[#10B981]" : "bg-[#9CA3AF]",
              ].join(" ")}
            />
            <span className="hidden sm:inline">
              {demoEnabled ? "Demo Modu: Açık" : "Demo Modu"}
            </span>
            <span className="sm:hidden">Demo</span>
          </Button>

          <Button
            size="sm"
            variant="primary"
            onClick={onOpenRoi}
            aria-label="ROI kalibrasyon editörünü aç"
            className="min-h-[36px]"
          >
            <svg
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              aria-hidden="true"
            >
              <polygon points="12 2 22 8.5 22 15.5 12 22 2 15.5 2 8.5 12 2" />
            </svg>
            <span className="hidden sm:inline">ROI Kalibrasyon</span>
            <span className="sm:hidden">ROI</span>
          </Button>
        </div>
      </div>

      {/* Compact mobile telemetry strip */}
      <div className="flex items-center justify-between border-t border-[#1F2937] bg-[#0B0F14]/80 px-3 py-1.5 text-[11px] md:hidden">
        <div className="flex items-center gap-2">
          <Badge variant={wsBadgeVariant} dot>
            {wsStatus === "connected" ? "WS" : "Çevrimdışı"}
          </Badge>
          <Badge variant={cameraOk ? "success" : "warning"} dot>
            {cameraOk ? "Kamera" : "Bekliyor"}
          </Badge>
        </div>
        <span className="font-mono tabular-nums text-[#9CA3AF]">
          Boş {freeCount}/{totalCapacity} · {fps.toFixed(0)} FPS
        </span>
      </div>
    </header>
  );
};
