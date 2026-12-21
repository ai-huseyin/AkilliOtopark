import React from "react";
import type { DashboardStateOut } from "../../types/telemetry";
import { Badge, Button, Card, CardHeader } from "../ui";

export interface SettingsViewProps {
  telemetry: DashboardStateOut | null;
  onOpenRoi: () => void;
}

export const SettingsView: React.FC<SettingsViewProps> = ({
  telemetry,
  onOpenRoi,
}) => {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader
          title="Kamera ve Donanım Özeti"
          subtitle="Aktif kaynak ve seri port durumu"
          action={
            <Badge variant={telemetry?.demo_mode ? "info" : "neutral"} dot>
              {telemetry?.demo_mode ? "Demo Modu" : "Canlı Mod"}
            </Badge>
          }
        />
        <div className="mt-4 space-y-2.5 text-xs">
          <div className="flex items-center justify-between rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2.5">
            <span className="text-[#9CA3AF]">Kamera Kaynağı</span>
            <span className="font-mono text-[#F3F4F6]">
              {telemetry?.camera_source_type ?? "demo"}
            </span>
          </div>
          <div className="flex items-center justify-between rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2.5">
            <span className="text-[#9CA3AF]">Donanım Modu</span>
            <span className="font-mono text-[#F3F4F6]">
              {telemetry?.hardware_mode ?? "simulated"}
            </span>
          </div>
        </div>
      </Card>

      <Card>
        <CardHeader
          title="Kalibrasyon ve Sistem Ayarları"
          subtitle="ROI koordinatları ve eşik yapılandırması"
        />
        <div className="mt-4 space-y-3 text-xs text-[#9CA3AF]">
          <p>
            Park alanı poligonlarını (P1–P4) tarayıcı üzerinden güncellemek için ROI
            kalibrasyon editörünü açabilirsiniz. Detaylı kamera/port ayarları Faz 13
            ile eklenecektir.
          </p>
          <Button variant="primary" size="md" onClick={onOpenRoi}>
            ROI Kalibrasyonunu Aç
          </Button>
        </div>
      </Card>
    </div>
  );
};
