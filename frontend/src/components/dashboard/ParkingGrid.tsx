import React, { useState } from "react";
import { apiClient } from "../../services/apiClient";
import type { SpotCode } from "../../types/roi";
import type { ParkingSpotOut } from "../../types/telemetry";
import { Badge, Button, Card, CardHeader, EmptyState, useToast } from "../ui";

export interface ParkingGridProps {
  spots: ParkingSpotOut[];
  onOpenRoi: () => void;
}

function formatLastChanged(iso: string | null): string {
  if (!iso) return "Henüz değişmedi";
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return "—";
  return parsed.toLocaleTimeString("tr-TR", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export const ParkingGrid: React.FC<ParkingGridProps> = ({ spots, onOpenRoi }) => {
  const { showToast } = useToast();
  const [pendingSpot, setPendingSpot] = useState<SpotCode | null>(null);

  const handleOverride = async (spot: ParkingSpotOut) => {
    if (pendingSpot !== null) return;
    const nextOccupied = !spot.is_occupied;
    setPendingSpot(spot.code);
    try {
      const res = await apiClient.overrideSpot(spot.code, nextOccupied);
      showToast(res.message, "success");
    } catch (err) {
      showToast(
        err instanceof Error
          ? err.message
          : `${spot.code} durumu güncellenemedi`,
        "error"
      );
    } finally {
      setPendingSpot(null);
    }
  };

  return (
    <Card>
      <CardHeader
        title="Park Yeri Durum Matrisi (P1–P4)"
        subtitle="Gerçek zamanlı ROI doluluk durumu ve manuel düzeltme"
        action={
          <Button size="sm" variant="ghost" onClick={onOpenRoi}>
            ROI Düzenle
          </Button>
        }
      />

      {spots.length === 0 ? (
        <div className="mt-4">
          <EmptyState
            title="Park yeri verisi bulunamadı"
            description="Veritabanında tanımlı P1–P4 park alanı kaydı yok."
          />
        </div>
      ) : (
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          {spots.map((spot) => {
            const occupied = spot.is_occupied;
            const confidencePct = Math.round(spot.confidence * 100);
            const isUpdating = pendingSpot === spot.code;

            return (
              <div
                key={spot.code}
                className={[
                  "flex flex-col justify-between rounded border border-[#1F2937] border-l-4 bg-[#161E2E] p-3.5",
                  occupied ? "border-l-[#EF4444]" : "border-l-[#10B981]",
                ].join(" ")}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-base font-bold text-[#F3F4F6]">
                        {spot.code}
                      </span>
                      <span className="text-xs text-[#9CA3AF]">{spot.name}</span>
                    </div>
                    <p className="mt-1 font-mono text-[11px] tabular-nums text-[#9CA3AF]">
                      Son değişim: {formatLastChanged(spot.last_changed_at)}
                    </p>
                  </div>

                  <Badge variant={occupied ? "danger" : "success"} dot>
                    {occupied ? "DOLU" : "BOŞ"}
                  </Badge>
                </div>

                {/* Confidence bar & manual override */}
                <div className="mt-3 space-y-2.5">
                  <div>
                    <div className="flex items-center justify-between text-[11px] text-[#9CA3AF]">
                      <span>Tespit Güveni</span>
                      <span className="font-mono font-medium tabular-nums text-[#F3F4F6]">
                        %{confidencePct}
                      </span>
                    </div>
                    <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-[#0B0F14]">
                      <div
                        className={[
                          "h-full transition-all duration-200",
                          occupied ? "bg-[#EF4444]" : "bg-[#10B981]",
                        ].join(" ")}
                        style={{ width: `${Math.max(0, Math.min(100, confidencePct))}%` }}
                      />
                    </div>
                  </div>

                  <div className="flex items-center justify-end border-t border-[#1F2937] pt-2.5">
                    <Button
                      size="sm"
                      variant="secondary"
                      loading={isUpdating}
                      disabled={pendingSpot !== null && !isUpdating}
                      onClick={() => void handleOverride(spot)}
                      aria-label={`${spot.code} durumunu manuel olarak ${
                        occupied ? "boş" : "dolu"
                      } yap`}
                    >
                      {occupied ? "Boş İşaretle" : "Dolu İşaretle"}
                    </Button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
};
