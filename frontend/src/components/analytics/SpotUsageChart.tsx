import React from "react";
import type { SpotSummaryOut } from "../../types/analytics";
import { Badge, Card, CardHeader } from "../ui";

export interface SpotUsageChartProps {
  spots: SpotSummaryOut[];
}

function formatDuration(seconds: number | null): string {
  if (seconds === null || Number.isNaN(seconds)) {
    return "—";
  }
  if (seconds < 60) {
    return `${seconds.toFixed(0)} sn`;
  }
  const mins = Math.floor(seconds / 60);
  const rem = Math.round(seconds % 60);
  return `${mins} dk ${rem} sn`;
}

const SpotUsageChart: React.FC<SpotUsageChartProps> = ({ spots }) => {
  const maxEntries = Math.max(
    1,
    ...spots.map((s) => Math.max(s.enter_events, s.total_events))
  );
  const maxDuration = Math.max(
    1,
    ...spots.map((s) => s.avg_duration_seconds ?? 0)
  );

  return (
    <Card>
      <CardHeader
        title="Park Yeri Kullanım Dağılımı (P1–P4)"
        subtitle="Bölme bazlı toplam giriş sayısı ve ortalama kalış süresi"
      />

      <div className="mt-4 space-y-3">
        {spots.map((spot) => {
          const entryCount = spot.enter_events || spot.total_events;
          const entryPct = Math.min(100, (entryCount / maxEntries) * 100);
          const durationVal = spot.avg_duration_seconds ?? 0;
          const durationPct = Math.min(100, (durationVal / maxDuration) * 100);

          return (
            <div
              key={spot.spot_code}
              className="rounded-lg border border-[#1F2937] bg-[#0B0F19] p-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-sm font-semibold text-[#F3F4F6]">
                    {spot.spot_code}
                  </span>
                  <Badge
                    variant={spot.is_occupied ? "danger" : "success"}
                    dot
                  >
                    {spot.is_occupied ? "DOLU" : "BOŞ"}
                  </Badge>
                </div>

                <div className="flex items-center gap-4 font-mono text-xs tabular-nums">
                  <span className="text-[#38BDF8]">
                    {entryCount} giriş
                  </span>
                  <span className="text-[#10B981]">
                    Ort: {formatDuration(spot.avg_duration_seconds)}
                  </span>
                </div>
              </div>

              <div className="mt-2.5 space-y-1.5">
                <div className="flex items-center gap-2">
                  <span className="w-16 shrink-0 text-[11px] text-[#9CA3AF]">
                    Girişler
                  </span>
                  <div className="h-2 flex-1 overflow-hidden rounded-full bg-[#1F2937]">
                    <div
                      className="h-full rounded-full bg-[#38BDF8] transition-all duration-300"
                      style={{ width: `${entryPct}%` }}
                    />
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <span className="w-16 shrink-0 text-[11px] text-[#9CA3AF]">
                    Kalış
                  </span>
                  <div className="h-2 flex-1 overflow-hidden rounded-full bg-[#1F2937]">
                    <div
                      className="h-full rounded-full bg-[#10B981] transition-all duration-300"
                      style={{ width: `${durationPct}%` }}
                    />
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
};

export default SpotUsageChart;
