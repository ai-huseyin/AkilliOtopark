import React from "react";
import type { DashboardStateOut } from "../types/telemetry";
import { HardwareControlPanel } from "../components/dashboard/HardwareControlPanel";
import { LiveFeedPanel } from "../components/dashboard/LiveFeedPanel";
import { ParkingGrid } from "../components/dashboard/ParkingGrid";
import { Badge, Card, SkeletonCard } from "../components/ui";

export interface DashboardPageProps {
  telemetry: DashboardStateOut | null;
  onOpenRoi: () => void;
}

const BARRIER_TEXT: Record<DashboardStateOut["barrier_state"], string> = {
  OPEN: "AÇIK",
  CLOSED: "KAPALI",
  AUTO: "OTOMATİK",
  ERROR: "HATA",
};

export const DashboardPage: React.FC<DashboardPageProps> = ({
  telemetry,
  onOpenRoi,
}) => {
  if (!telemetry) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
        </div>
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
          <div className="xl:col-span-7">
            <SkeletonCard lines={6} />
          </div>
          <div className="xl:col-span-5">
            <SkeletonCard lines={6} />
          </div>
        </div>
      </div>
    );
  }

  const barrierVariant =
    telemetry.barrier_state === "OPEN"
      ? "success"
      : telemetry.barrier_state === "ERROR"
        ? "danger"
        : "neutral";

  return (
    <div className="space-y-4">
      {/* KPI Summary Row (tabular-nums) */}
      <section aria-label="Özet telemetri göstergeleri" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Card>
          <p className="text-xs font-medium text-[#9CA3AF]">Boş Yer</p>
          <p
            className={[
              "mt-1.5 font-mono text-2xl font-semibold tabular-nums",
              telemetry.free_count > 0 ? "text-[#10B981]" : "text-[#EF4444]",
            ].join(" ")}
          >
            {telemetry.free_count}
            <span className="text-sm font-normal text-[#9CA3AF]">
              {" "}
              / {telemetry.total_capacity}
            </span>
          </p>
        </Card>

        <Card>
          <p className="text-xs font-medium text-[#9CA3AF]">Doluluk Oranı</p>
          <p className="mt-1.5 font-mono text-2xl font-semibold tabular-nums text-[#F3F4F6]">
            %{telemetry.occupancy_rate.toFixed(0)}
          </p>
        </Card>

        <Card>
          <p className="text-xs font-medium text-[#9CA3AF]">Giriş Sensörü</p>
          <p className="mt-1.5 font-mono text-2xl font-semibold tabular-nums text-[#38BDF8]">
            {telemetry.ultrasonic_cm != null
              ? `${telemetry.ultrasonic_cm.toFixed(1)} cm`
              : "—"}
          </p>
        </Card>

        <Card>
          <p className="text-xs font-medium text-[#9CA3AF]">Bariyer Durumu</p>
          <div className="mt-2 flex items-center gap-2">
            <Badge variant={barrierVariant} dot>
              {BARRIER_TEXT[telemetry.barrier_state]}
            </Badge>
          </div>
        </Card>
      </section>

      {/* Main Control Room Grid */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="space-y-4 xl:col-span-7">
          <LiveFeedPanel
            sourceType={telemetry.camera_source_type}
            cameraConnected={telemetry.camera_connected}
            demoMode={telemetry.demo_mode}
            fps={telemetry.fps}
            onOpenRoi={onOpenRoi}
          />
          <ParkingGrid spots={telemetry.spots} onOpenRoi={onOpenRoi} />
        </div>

        <div className="xl:col-span-5">
          <HardwareControlPanel telemetry={telemetry} />
        </div>
      </div>
    </div>
  );
};
