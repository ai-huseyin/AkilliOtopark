import React from "react";
import type { DashboardStateOut } from "../../types/telemetry";
import { Badge, Button, Card, CardHeader, SkeletonCard } from "../ui";

export interface DashboardViewProps {
  telemetry: DashboardStateOut | null;
  onOpenRoi: () => void;
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  telemetry,
  onOpenRoi,
}) => {
  if (!telemetry) {
    return (
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="lg:col-span-8">
          <SkeletonCard lines={4} />
        </div>
        <div className="lg:col-span-4">
          <SkeletonCard lines={4} />
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Card>
          <p className="text-xs text-[#9CA3AF]">Boş Alan</p>
          <p className="mt-1 font-mono text-2xl font-semibold tabular-nums text-[#10B981]">
            {telemetry.free_count}
            <span className="text-sm text-[#9CA3AF]">/{telemetry.total_capacity}</span>
          </p>
        </Card>
        <Card>
          <p className="text-xs text-[#9CA3AF]">Dolu Alan</p>
          <p className="mt-1 font-mono text-2xl font-semibold tabular-nums text-[#EF4444]">
            {telemetry.occupied_count}
          </p>
        </Card>
        <Card>
          <p className="text-xs text-[#9CA3AF]">Doluluk Oranı</p>
          <p className="mt-1 font-mono text-2xl font-semibold tabular-nums text-[#F3F4F6]">
            %{telemetry.occupancy_rate.toFixed(0)}
          </p>
        </Card>
        <Card>
          <p className="text-xs text-[#9CA3AF]">Akış Hızı</p>
          <p className="mt-1 font-mono text-2xl font-semibold tabular-nums text-[#38BDF8]">
            {telemetry.fps.toFixed(1)} <span className="text-xs">FPS</span>
          </p>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader
            title="Park Alanları (P1–P4)"
            subtitle="Gerçek zamanlı ROI doluluk durumu"
            action={
              <Button size="sm" variant="primary" onClick={onOpenRoi}>
                ROI Düzenle
              </Button>
            }
          />
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {telemetry.spots.map((spot) => (
              <div
                key={spot.code}
                className={[
                  "rounded border p-3",
                  spot.is_occupied
                    ? "border-[#EF4444]/40 bg-[#EF4444]/10"
                    : "border-[#10B981]/40 bg-[#10B981]/10",
                ].join(" ")}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-sm font-semibold text-[#F3F4F6]">
                    {spot.code}
                  </span>
                  <Badge variant={spot.is_occupied ? "danger" : "success"} dot>
                    {spot.is_occupied ? "DOLU" : "BOŞ"}
                  </Badge>
                </div>
                <p className="mt-2 font-mono text-[11px] tabular-nums text-[#9CA3AF]">
                  Güven: %{(spot.confidence * 100).toFixed(0)}
                </p>
              </div>
            ))}
          </div>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader
            title="Donanım Telemetrisi"
            subtitle={
              telemetry.hardware_mode === "serial"
                ? "Arduino UNO Seri Köprü"
                : "Donanım Simülatörü"
            }
            action={
              <Badge variant={telemetry.hardware_connected ? "success" : "warning"} dot>
                {telemetry.barrier_state}
              </Badge>
            }
          />
          <div className="mt-4 space-y-2.5 font-mono text-xs">
            <div className="flex items-center justify-between rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2">
              <span className="text-[#9CA3AF]">HC-SR04 Mesafe</span>
              <span className="tabular-nums text-[#38BDF8]">
                {telemetry.ultrasonic_cm != null
                  ? `${telemetry.ultrasonic_cm.toFixed(1)} cm`
                  : "—"}
              </span>
            </div>
            <div className="rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2 text-[#10B981]">
              <p className="truncate">{telemetry.lcd_line1 || "AI-PARK READY"}</p>
              <p className="truncate">{telemetry.lcd_line2 || "FREE: 4/4"}</p>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
};
