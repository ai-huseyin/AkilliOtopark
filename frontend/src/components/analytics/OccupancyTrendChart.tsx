import React, { useMemo, useState } from "react";
import type { TrendPointOut, TrendRange } from "../../types/analytics";
import { Card, CardHeader, EmptyState } from "../ui";

export interface OccupancyTrendChartProps {
  points: TrendPointOut[];
  range: TrendRange;
  onRangeChange: (nextRange: TrendRange) => void;
  loading?: boolean;
}

const RANGE_OPTIONS: { id: TrendRange; label: string }[] = [
  { id: "1h", label: "Son 1 Saat" },
  { id: "today", label: "Bugün" },
  { id: "7d", label: "Son 7 Gün" },
];

const SVG_WIDTH = 640;
const SVG_HEIGHT = 220;
const PAD_LEFT = 38;
const PAD_RIGHT = 16;
const PAD_TOP = 16;
const PAD_BOTTOM = 30;

const OccupancyTrendChart: React.FC<OccupancyTrendChartProps> = ({
  points,
  range,
  onRangeChange,
  loading = false,
}) => {
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);

  const chartData = useMemo(() => {
    const plotW = SVG_WIDTH - PAD_LEFT - PAD_RIGHT;
    const plotH = SVG_HEIGHT - PAD_TOP - PAD_BOTTOM;

    if (points.length === 0) {
      return { coords: [], polyline: "", areaPath: "", plotW, plotH };
    }

    const coords = points.map((pt, idx) => {
      const x =
        points.length === 1
          ? PAD_LEFT + plotW / 2
          : PAD_LEFT + (idx / (points.length - 1)) * plotW;
      const clampedRate = Math.max(0, Math.min(100, pt.occupancy_rate));
      const y = PAD_TOP + plotH - (clampedRate / 100) * plotH;
      return { x, y, point: pt };
    });

    const polyline = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
    const first = coords[0];
    const last = coords[coords.length - 1];
    const baseY = PAD_TOP + plotH;
    const areaPath = `M ${first.x.toFixed(1)} ${baseY} L ${coords
      .map((c) => `${c.x.toFixed(1)} ${c.y.toFixed(1)}`)
      .join(" L ")} L ${last.x.toFixed(1)} ${baseY} Z`;

    return { coords, polyline, areaPath, plotW, plotH };
  }, [points]);

  const activeCoord =
    hoverIndex !== null && chartData.coords[hoverIndex]
      ? chartData.coords[hoverIndex]
      : chartData.coords[chartData.coords.length - 1] ?? null;

  return (
    <Card>
      <CardHeader
        title="Doluluk Trend Grafiği"
        subtitle="Zaman serisi bazlı otopark doluluk oranı (%)"
        action={
          <div
            role="tablist"
            aria-label="Trend zaman aralığı"
            className="inline-flex rounded-lg border border-[#1F2937] bg-[#0B0F19] p-0.5"
          >
            {RANGE_OPTIONS.map((opt) => {
              const active = range === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => onRangeChange(opt.id)}
                  className={[
                    "rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                    active
                      ? "bg-[#38BDF8]/15 text-[#38BDF8]"
                      : "text-[#9CA3AF] hover:text-[#F3F4F6]",
                  ].join(" ")}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        }
      />

      {points.length === 0 && !loading ? (
        <div className="mt-4">
          <EmptyState
            title="Trend Verisi Bulunamadı"
            description="Seçilen zaman aralığında henüz telemetri kaydı yok."
          />
        </div>
      ) : (
        <div className="mt-4 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#9CA3AF]">
            <div className="flex items-center gap-3">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-[#38BDF8]" />
                Doluluk (%)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-0.5 w-3 bg-[#F59E0B]" />
                %75 Eşiği
              </span>
            </div>

            {activeCoord && (
              <div className="font-mono tabular-nums text-[#F3F4F6]">
                <span className="text-[#9CA3AF]">{activeCoord.point.label}</span>
                {" · "}
                <span className="text-[#38BDF8]">
                  %{activeCoord.point.occupancy_rate.toFixed(0)}
                </span>
                {" ("}
                {activeCoord.point.occupied_count}/4
                {")"}
              </div>
            )}
          </div>

          <div className="w-full overflow-hidden rounded-lg border border-[#1F2937] bg-[#0B0F19] p-2">
            <svg
              viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
              className="h-auto w-full select-none"
              role="img"
              aria-label="Doluluk trend çizgi grafiği"
              onMouseLeave={() => setHoverIndex(null)}
            >
              {/* Horizontal percentage grid lines */}
              {[0, 25, 50, 75, 100].map((pct) => {
                const y =
                  PAD_TOP +
                  chartData.plotH -
                  (pct / 100) * chartData.plotH;
                const isThreshold = pct === 75;
                return (
                  <g key={pct}>
                    <line
                      x1={PAD_LEFT}
                      y1={y}
                      x2={SVG_WIDTH - PAD_RIGHT}
                      y2={y}
                      stroke={isThreshold ? "#F59E0B" : "#1F2937"}
                      strokeOpacity={isThreshold ? 0.45 : 0.9}
                      strokeWidth={1}
                      strokeDasharray={isThreshold ? "4 4" : undefined}
                    />
                    <text
                      x={PAD_LEFT - 6}
                      y={y + 3}
                      textAnchor="end"
                      fill="#9CA3AF"
                      fontSize="10"
                      fontFamily="ui-monospace, monospace"
                    >
                      {pct}%
                    </text>
                  </g>
                );
              })}

              {/* Subtle area under curve */}
              {chartData.areaPath && (
                <path
                  d={chartData.areaPath}
                  fill="#38BDF8"
                  fillOpacity={0.08}
                />
              )}

              {/* SCADA thin primary line */}
              {chartData.polyline && (
                <polyline
                  fill="none"
                  stroke="#38BDF8"
                  strokeWidth={2}
                  strokeLinejoin="round"
                  strokeLinecap="round"
                  points={chartData.polyline}
                />
              )}

              {/* X-axis sparse labels */}
              {chartData.coords.map((c, idx) => {
                const total = chartData.coords.length;
                const showLabel =
                  total <= 6 ||
                  idx === 0 ||
                  idx === total - 1 ||
                  idx === Math.floor(total / 2);
                if (!showLabel) return null;
                return (
                  <text
                    key={`${c.point.timestamp}-lbl`}
                    x={c.x}
                    y={SVG_HEIGHT - 8}
                    textAnchor={
                      idx === 0
                        ? "start"
                        : idx === total - 1
                          ? "end"
                          : "middle"
                    }
                    fill="#9CA3AF"
                    fontSize="10"
                    fontFamily="ui-monospace, monospace"
                  >
                    {c.point.label}
                  </text>
                );
              })}

              {/* Interactive points */}
              {chartData.coords.map((c, idx) => {
                const isActive = activeCoord === c;
                return (
                  <g key={c.point.timestamp}>
                    {isActive && (
                      <line
                        x1={c.x}
                        y1={PAD_TOP}
                        x2={c.x}
                        y2={PAD_TOP + chartData.plotH}
                        stroke="#38BDF8"
                        strokeOpacity={0.3}
                        strokeWidth={1}
                        strokeDasharray="2 2"
                      />
                    )}
                    <circle
                      cx={c.x}
                      cy={c.y}
                      r={isActive ? 4.5 : 2.5}
                      fill={isActive ? "#38BDF8" : "#0B0F19"}
                      stroke="#38BDF8"
                      strokeWidth={1.75}
                      className="cursor-pointer"
                      onMouseEnter={() => setHoverIndex(idx)}
                    />
                  </g>
                );
              })}
            </svg>
          </div>
        </div>
      )}
    </Card>
  );
};

export default OccupancyTrendChart;
