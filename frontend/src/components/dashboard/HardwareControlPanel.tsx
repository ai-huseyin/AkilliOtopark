import React, { useState } from "react";
import { apiClient } from "../../services/apiClient";
import type { DashboardStateOut } from "../../types/telemetry";
import { Badge, Button, Card, CardHeader, useToast } from "../ui";

export interface HardwareControlPanelProps {
  telemetry: DashboardStateOut;
}

const BARRIER_LABELS: Record<DashboardStateOut["barrier_state"], string> = {
  OPEN: "AÇIK",
  CLOSED: "KAPALI",
  AUTO: "OTOMATİK",
  ERROR: "HATA",
};

export const HardwareControlPanel: React.FC<HardwareControlPanelProps> = ({
  telemetry,
}) => {
  const { showToast } = useToast();
  const [pendingAction, setPendingAction] = useState<"open" | "close" | "auto" | null>(
    null
  );

  const isCapacityZero = telemetry.free_count <= 0;

  const handleBarrierAction = async (action: "open" | "close" | "auto") => {
    if (pendingAction !== null) return;
    if (action === "open" && isCapacityZero) {
      showToast(
        "Otopark dolu (0 boş yer). Güvenlik kilidi bariyer açmayı engelledi.",
        "warning"
      );
      return;
    }

    setPendingAction(action);
    try {
      const res = await apiClient.controlBarrier(action);
      showToast(res.message, res.accepted ? "success" : "warning");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Bariyer komutu gönderilemedi",
        "error"
      );
    } finally {
      setPendingAction(null);
    }
  };

  const barrierBadgeVariant =
    telemetry.barrier_state === "OPEN"
      ? "success"
      : telemetry.barrier_state === "ERROR"
        ? "danger"
        : "neutral";

  return (
    <Card className="flex flex-col justify-between">
      <div>
        <CardHeader
          title="Donanım & Bariyer Kontrolü"
          subtitle={
            telemetry.hardware_mode === "serial"
              ? "Arduino UNO R3 (Seri Köprü)"
              : "Donanım Simülatörü"
          }
          action={
            <Badge variant={barrierBadgeVariant} dot>
              {BARRIER_LABELS[telemetry.barrier_state]}
            </Badge>
          }
        />

        {/* Safety Interlock Warning when capacity is 0 */}
        {isCapacityZero && (
          <div
            role="alert"
            className="mt-3 rounded border border-[#F59E0B]/40 bg-[#F59E0B]/10 px-3 py-2 text-xs text-[#F59E0B]"
          >
            Otopark kapasitesi dolu (0/4). Güvenlik kilidi nedeniyle bariyer manuel
            olarak açılamaz.
          </div>
        )}

        {/* One-Click Barrier Action Buttons */}
        <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-3">
          <Button
            size="md"
            variant="success"
            loading={pendingAction === "open"}
            disabled={isCapacityZero || (pendingAction !== null && pendingAction !== "open")}
            onClick={() => void handleBarrierAction("open")}
            aria-label="Giriş bariyerini aç"
          >
            Bariyeri Aç
          </Button>
          <Button
            size="md"
            variant="danger"
            loading={pendingAction === "close"}
            disabled={pendingAction !== null && pendingAction !== "close"}
            onClick={() => void handleBarrierAction("close")}
            aria-label="Giriş bariyerini kapat"
          >
            Bariyeri Kapat
          </Button>
          <Button
            size="md"
            variant="secondary"
            loading={pendingAction === "auto"}
            disabled={pendingAction !== null && pendingAction !== "auto"}
            onClick={() => void handleBarrierAction("auto")}
            aria-label="Bariyeri otomatik moda al"
          >
            Otomatik
          </Button>
        </div>

        {/* Live Arduino Component Summary */}
        <div className="mt-4 space-y-2.5">
          <div className="flex items-center justify-between rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2.5">
            <div>
              <p className="text-xs font-medium text-[#F3F4F6]">HC-SR04 Sensör</p>
              <p className="text-[11px] text-[#9CA3AF]">Pin D6 (Trig) / D7 (Echo)</p>
            </div>
            <div className="text-right">
              <p className="font-mono text-sm font-semibold tabular-nums text-[#38BDF8]">
                {telemetry.ultrasonic_cm != null
                  ? `${telemetry.ultrasonic_cm.toFixed(1)} cm`
                  : "—"}
              </p>
              <p className="text-[11px] text-[#9CA3AF]">
                {telemetry.gate_trigger ? "Araç Algılandı" : "Beklemede"}
              </p>
            </div>
          </div>

          <div className="flex items-center justify-between rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2.5">
            <div>
              <p className="text-xs font-medium text-[#F3F4F6]">Durum LED&apos;leri</p>
              <p className="text-[11px] text-[#9CA3AF]">D4 Yeşil / D5 Kırmızı</p>
            </div>
            <div className="flex items-center gap-3">
              <span className="inline-flex items-center gap-1.5 text-xs text-[#F3F4F6]">
                <span
                  aria-hidden="true"
                  className={[
                    "h-2.5 w-2.5 rounded-full border",
                    telemetry.led_green
                      ? "border-[#10B981] bg-[#10B981]"
                      : "border-[#374151] bg-[#111827]",
                  ].join(" ")}
                />
                Yeşil
              </span>
              <span className="inline-flex items-center gap-1.5 text-xs text-[#F3F4F6]">
                <span
                  aria-hidden="true"
                  className={[
                    "h-2.5 w-2.5 rounded-full border",
                    telemetry.led_red
                      ? "border-[#EF4444] bg-[#EF4444]"
                      : "border-[#374151] bg-[#111827]",
                  ].join(" ")}
                />
                Kırmızı
              </span>
            </div>
          </div>

          {/* 16x2 I2C LCD Preview */}
          <div className="rounded border border-[#1F2937] bg-[#0B0F14] p-3">
            <div className="mb-1.5 flex items-center justify-between text-[11px] text-[#9CA3AF]">
              <span>16x2 I2C LCD Önizleme</span>
              <span className="font-mono">A4 / A5</span>
            </div>
            <div className="rounded border border-[#10B981]/30 bg-[#071A12] px-3 py-2 font-mono text-xs tracking-wider text-[#10B981]">
              <p className="truncate">{telemetry.lcd_line1 || "AI-PARK READY   "}</p>
              <p className="truncate">{telemetry.lcd_line2 || "FREE: 4/4       "}</p>
            </div>
          </div>
        </div>
      </div>
    </Card>
  );
};
