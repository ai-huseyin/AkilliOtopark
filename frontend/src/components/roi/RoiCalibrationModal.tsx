import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { getApiToken } from "../../services/apiClient";
import {
  FrameResolution,
  NormalizedPoint,
  PARKING_SLOTS,
  ROIMap,
  ROIStateResponse,
  SpotCode,
} from "../../types/roi";

export interface RoiCalibrationModalProps {
  isOpen: boolean;
  onClose: () => void;
  apiBaseUrl?: string;
  onSaved?: (data: ROIStateResponse) => void;
}

interface ToastMessage {
  id: number;
  type: "success" | "error" | "info";
  text: string;
}

const SLOT_COLORS: Record<SpotCode, { stroke: string; fill: string; badge: string }> = {
  P1: { stroke: "#10B981", fill: "rgba(16, 185, 129, 0.16)", badge: "bg-[#10B981]/15 text-[#10B981] border-[#10B981]/40" },
  P2: { stroke: "#38BDF8", fill: "rgba(56, 189, 248, 0.16)", badge: "bg-[#38BDF8]/15 text-[#38BDF8] border-[#38BDF8]/40" },
  P3: { stroke: "#F59E0B", fill: "rgba(245, 158, 11, 0.16)", badge: "bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/40" },
  P4: { stroke: "#F3F4F6", fill: "rgba(243, 244, 246, 0.14)", badge: "bg-[#F3F4F6]/15 text-[#F3F4F6] border-[#F3F4F6]/40" },
};

const clamp01 = (value: number): number => Math.min(1, Math.max(0, Number(value.toFixed(4))));

const cloneRois = (source: ROIMap): ROIMap => ({
  P1: source.P1.map(([x, y]) => [x, y]),
  P2: source.P2.map(([x, y]) => [x, y]),
  P3: source.P3.map(([x, y]) => [x, y]),
  P4: source.P4.map(([x, y]) => [x, y]),
});

export const RoiCalibrationModal: React.FC<RoiCalibrationModalProps> = ({
  isOpen,
  onClose,
  apiBaseUrl = "",
  onSaved,
}) => {
  const [rois, setRois] = useState<ROIMap | null>(null);
  const [resolution, setResolution] = useState<FrameResolution>({ width: 640, height: 360 });
  const [version, setVersion] = useState<number>(1);
  const [activeSlot, setActiveSlot] = useState<SpotCode>("P1");

  const [loading, setLoading] = useState<boolean>(false);
  const [saving, setSaving] = useState<boolean>(false);
  const [resetting, setResetting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const [snapshotUrl, setSnapshotUrl] = useState<string>("");
  const [snapshotLoaded, setSnapshotLoaded] = useState<boolean>(false);
  const [snapshotError, setSnapshotError] = useState<boolean>(false);

  const [quickPlaceMode, setQuickPlaceMode] = useState<boolean>(false);
  const [quickPoints, setQuickPoints] = useState<NormalizedPoint[]>([]);

  const [draggingVertex, setDraggingVertex] = useState<{
    slot: SpotCode;
    index: number;
  } | null>(null);

  const [toast, setToast] = useState<ToastMessage | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);

  const showToast = useCallback((type: ToastMessage["type"], text: string) => {
    setToast({ id: Date.now(), type, text });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 3500);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const refreshSnapshot = useCallback(() => {
    setSnapshotLoaded(false);
    setSnapshotError(false);
    setSnapshotUrl(`${apiBaseUrl}/api/camera/snapshot?t=${Date.now()}`);
  }, [apiBaseUrl]);

  const fetchRois = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(`${apiBaseUrl}/api/roi`);
      if (!response.ok) {
        throw new Error(`ROI verisi alınamadı (HTTP ${response.status})`);
      }
      const data: ROIStateResponse = await response.json();
      setRois(cloneRois(data.rois));
      setResolution(data.resolution);
      setVersion(data.version);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Bilinmeyen bir hata oluştu.";
      setError(message);
    } finally {
      setLoading(false);
    }
  }, [apiBaseUrl]);

  useEffect(() => {
    if (!isOpen) return;
    fetchRois();
    refreshSnapshot();
    setQuickPlaceMode(false);
    setQuickPoints([]);
  }, [isOpen, fetchRois, refreshSnapshot]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        if (quickPlaceMode) {
          setQuickPlaceMode(false);
          setQuickPoints([]);
        } else {
          onClose();
        }
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose, quickPlaceMode]);

  const clientToNormalized = useCallback(
    (clientX: number, clientY: number): NormalizedPoint | null => {
      const svg = svgRef.current;
      if (!svg) return null;
      const rect = svg.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return null;
      const nx = clamp01((clientX - rect.left) / rect.width);
      const ny = clamp01((clientY - rect.top) / rect.height);
      return [nx, ny];
    },
    []
  );

  const handleSvgPointerDown = (event: React.PointerEvent<SVGSVGElement>) => {
    if (!quickPlaceMode || !rois) return;
    const pt = clientToNormalized(event.clientX, event.clientY);
    if (!pt) return;

    const nextPoints = [...quickPoints, pt];
    if (nextPoints.length >= 4) {
      setRois((prev) =>
        prev
          ? {
              ...prev,
              [activeSlot]: nextPoints.slice(0, 4),
            }
          : prev
      );
      setQuickPoints([]);
      setQuickPlaceMode(false);
      showToast("info", `${activeSlot} için 4 köşe noktası yerleştirildi.`);
    } else {
      setQuickPoints(nextPoints);
    }
  };

  const handleVertexPointerDown = (
    event: React.PointerEvent<SVGCircleElement>,
    slot: SpotCode,
    index: number
  ) => {
    if (quickPlaceMode) return;
    event.stopPropagation();
    event.currentTarget.setPointerCapture(event.pointerId);
    setActiveSlot(slot);
    setDraggingVertex({ slot, index });
  };

  const handleSvgPointerMove = (event: React.PointerEvent<SVGSVGElement>) => {
    if (!draggingVertex || !rois) return;
    const pt = clientToNormalized(event.clientX, event.clientY);
    if (!pt) return;

    setRois((prev) => {
      if (!prev) return prev;
      const updated = prev[draggingVertex.slot].map((coord, idx) =>
        idx === draggingVertex.index ? pt : coord
      );
      return {
        ...prev,
        [draggingVertex.slot]: updated,
      };
    });
  };

  const handleSvgPointerUp = () => {
    if (draggingVertex) {
      setDraggingVertex(null);
    }
  };

  const handleSave = async () => {
    if (!rois) return;
    setSaving(true);
    try {
      const headers = new Headers({ "Content-Type": "application/json" });
      const token = getApiToken();
      if (token) {
        headers.set("Authorization", `Bearer ${token}`);
      }
      const response = await fetch(`${apiBaseUrl}/api/roi`, {
        method: "PUT",
        headers,
        body: JSON.stringify({ rois }),
      });

      if (!response.ok) {
        const errBody = await response.json().catch(() => ({}));
        const detail =
          typeof errBody?.detail === "string"
            ? errBody.detail
            : `Doğrulama veya sunucu hatası (HTTP ${response.status})`;
        throw new Error(detail);
      }

      const data: ROIStateResponse = await response.json();
      setRois(cloneRois(data.rois));
      setResolution(data.resolution);
      setVersion(data.version);
      showToast("success", "ROI kalibrasyonu kaydedildi ve tespit motoruna uygulandı.");
      onSaved?.(data);
    } catch (err) {
      const message = err instanceof Error ? err.message : "ROI kaydedilemedi.";
      showToast("error", message);
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    setResetting(true);
    setQuickPlaceMode(false);
    setQuickPoints([]);
    try {
      const headers = new Headers();
      const token = getApiToken();
      if (token) {
        headers.set("Authorization", `Bearer ${token}`);
      }
      const response = await fetch(`${apiBaseUrl}/api/roi/reset`, {
        method: "POST",
        headers,
      });
      if (!response.ok) {
        throw new Error(`Sıfırlama başarısız (HTTP ${response.status})`);
      }
      const data: ROIStateResponse = await response.json();
      setRois(cloneRois(data.rois));
      setResolution(data.resolution);
      setVersion(data.version);
      showToast("info", "Park alanları varsayılan 4'lü ızgara düzenine sıfırlandı.");
      onSaved?.(data);
    } catch (err) {
      const message = err instanceof Error ? err.message : "ROI sıfırlanamadı.";
      showToast("error", message);
    } finally {
      setResetting(false);
    }
  };

  const activePolygon = useMemo(() => {
    if (!rois) return [];
    return rois[activeSlot] ?? [];
  }, [rois, activeSlot]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-2 sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="roi-modal-title"
    >
      <div className="flex max-h-[95vh] w-full max-w-5xl flex-col overflow-hidden rounded-lg border border-[#1F2937] bg-[#111827] text-[#F3F4F6]">
        {/* Header */}
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1F2937] bg-[#0B0F14] px-4 py-3">
          <div className="flex items-center gap-3">
            <h2 id="roi-modal-title" className="text-base font-semibold tracking-tight">
              ROI Kalibrasyon Editörü
            </h2>
            <span className="rounded border border-[#1F2937] bg-[#161E2E] px-2 py-0.5 font-mono text-xs tabular-nums text-[#9CA3AF]">
              {resolution.width}x{resolution.height} · v{version}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={refreshSnapshot}
              className="min-h-[40px] rounded border border-[#1F2937] bg-[#161E2E] px-3 py-1.5 text-xs font-medium text-[#F3F4F6] transition hover:border-[#374151] focus-visible:outline-2 focus-visible:outline-[#38BDF8]"
              aria-label="Kameradan yeni referans kare al"
            >
              Kareyi Yenile
            </button>
            <button
              type="button"
              onClick={onClose}
              className="min-h-[40px] rounded border border-[#1F2937] bg-[#111827] px-3 py-1.5 text-xs font-medium text-[#9CA3AF] transition hover:border-[#374151] hover:text-[#F3F4F6] focus-visible:outline-2 focus-visible:outline-[#38BDF8]"
              aria-label="ROI editörünü kapat"
            >
              Kapat
            </button>
          </div>
        </header>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-4">
          {toast && (
            <div
              role="status"
              aria-live="polite"
              className={`mb-3 flex items-center justify-between rounded border px-3 py-2 text-xs font-medium ${
                toast.type === "success"
                  ? "border-[#10B981]/40 bg-[#10B981]/10 text-[#10B981]"
                  : toast.type === "error"
                    ? "border-[#EF4444]/40 bg-[#EF4444]/10 text-[#EF4444]"
                    : "border-[#38BDF8]/40 bg-[#38BDF8]/10 text-[#38BDF8]"
              }`}
            >
              <span>{toast.text}</span>
              <button
                type="button"
                onClick={() => setToast(null)}
                className="ml-3 text-[#9CA3AF] hover:text-[#F3F4F6]"
                aria-label="Bildirimi kapat"
              >
                ×
              </button>
            </div>
          )}

          {/* Slot selector & mode toolbar */}
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2" role="tablist" aria-label="Park Alanı Seçici">
              {PARKING_SLOTS.map((slot) => {
                const isActive = slot === activeSlot;
                return (
                  <button
                    key={slot}
                    type="button"
                    role="tab"
                    aria-selected={isActive}
                    onClick={() => {
                      setActiveSlot(slot);
                      setQuickPoints([]);
                    }}
                    className={`min-h-[44px] min-w-[56px] rounded border px-3 py-2 font-mono text-xs font-semibold transition focus-visible:outline-2 focus-visible:outline-[#38BDF8] ${
                      isActive
                        ? SLOT_COLORS[slot].badge
                        : "border-[#1F2937] bg-[#161E2E] text-[#9CA3AF] hover:border-[#374151] hover:text-[#F3F4F6]"
                    }`}
                  >
                    {slot}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={() => {
                setQuickPlaceMode((prev) => !prev);
                setQuickPoints([]);
              }}
              aria-pressed={quickPlaceMode}
              className={`min-h-[44px] rounded border px-3 py-2 text-xs font-medium transition focus-visible:outline-2 focus-visible:outline-[#38BDF8] ${
                quickPlaceMode
                  ? "border-[#F59E0B]/60 bg-[#F59E0B]/15 text-[#F59E0B]"
                  : "border-[#1F2937] bg-[#161E2E] text-[#F3F4F6] hover:border-[#374151]"
              }`}
            >
              {quickPlaceMode
                ? `4 Nokta Yerleştirme (${quickPoints.length}/4)`
                : "4 Nokta Hızlı Yerleştir"}
            </button>
          </div>

          {/* Main Interactive Canvas / Error / Loading */}
          {loading ? (
            <div className="flex aspect-video w-full animate-pulse items-center justify-center rounded border border-[#1F2937] bg-[#0B0F14] text-xs text-[#9CA3AF]">
              ROI koordinatları yükleniyor...
            </div>
          ) : error ? (
            <div className="flex aspect-video w-full flex-col items-center justify-center gap-3 rounded border border-[#EF4444]/40 bg-[#0B0F14] p-6 text-center">
              <p className="text-sm font-medium text-[#EF4444]">{error}</p>
              <button
                type="button"
                onClick={fetchRois}
                className="min-h-[44px] rounded border border-[#1F2937] bg-[#161E2E] px-4 py-2 text-xs font-medium text-[#F3F4F6] hover:border-[#374151]"
              >
                Tekrar Dene
              </button>
            </div>
          ) : (
            <div className="grid gap-4 lg:grid-cols-[1fr_240px]">
              {/* Snapshot + SVG Overlay */}
              <div className="relative aspect-video w-full overflow-hidden rounded border border-[#1F2937] bg-[#0B0F14] select-none">
                {!snapshotLoaded && !snapshotError && (
                  <div className="absolute inset-0 flex items-center justify-center text-xs text-[#9CA3AF]">
                    Kamera karesi yükleniyor...
                  </div>
                )}
                {snapshotError && (
                  <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-xs text-[#9CA3AF]">
                    <span>Kamera görüntüsü alınamadı (ızgara üzerinde düzenleyebilirsiniz).</span>
                  </div>
                )}
                {snapshotUrl && (
                  <img
                    src={snapshotUrl}
                    alt="ROI kalibrasyon kamera karesi"
                    onLoad={() => setSnapshotLoaded(true)}
                    onError={() => setSnapshotError(true)}
                    className={`h-full w-full object-fill pointer-events-none ${
                      snapshotLoaded ? "opacity-100" : "opacity-0"
                    }`}
                  />
                )}

                <svg
                  ref={svgRef}
                  viewBox="0 0 1000 1000"
                  preserveAspectRatio="none"
                  onPointerDown={handleSvgPointerDown}
                  onPointerMove={handleSvgPointerMove}
                  onPointerUp={handleSvgPointerUp}
                  onPointerCancel={handleSvgPointerUp}
                  className={`absolute inset-0 h-full w-full touch-none ${
                    quickPlaceMode ? "cursor-crosshair" : "cursor-default"
                  }`}
                >
                  {rois &&
                    PARKING_SLOTS.map((slot) => {
                      const pts = rois[slot];
                      const isActive = slot === activeSlot;
                      const style = SLOT_COLORS[slot];
                      const pointsAttr = pts
                        .map(([x, y]) => `${x * 1000},${y * 1000}`)
                        .join(" ");

                      const centroid = pts.reduce(
                        (acc, [x, y]) => [acc[0] + x / pts.length, acc[1] + y / pts.length],
                        [0, 0]
                      );

                      return (
                        <g key={slot}>
                          <polygon
                            points={pointsAttr}
                            fill={style.fill}
                            stroke={style.stroke}
                            strokeWidth={isActive ? 4 : 2}
                            strokeDasharray={isActive ? undefined : "8 6"}
                            opacity={isActive ? 1 : 0.7}
                            onClick={() => !quickPlaceMode && setActiveSlot(slot)}
                          />
                          <text
                            x={centroid[0] * 1000}
                            y={centroid[1] * 1000}
                            textAnchor="middle"
                            dominantBaseline="central"
                            fill={style.stroke}
                            fontSize="28"
                            fontWeight="700"
                            fontFamily="monospace"
                            className="pointer-events-none select-none"
                          >
                            {slot}
                          </text>

                          {isActive &&
                            !quickPlaceMode &&
                            pts.map(([x, y], idx) => (
                              <g key={`${slot}-v-${idx}`}>
                                <circle
                                  cx={x * 1000}
                                  cy={y * 1000}
                                  r={26}
                                  fill="transparent"
                                  className="cursor-grab active:cursor-grabbing"
                                  onPointerDown={(e) => handleVertexPointerDown(e, slot, idx)}
                                />
                                <circle
                                  cx={x * 1000}
                                  cy={y * 1000}
                                  r={10}
                                  fill="#0B0F14"
                                  stroke={style.stroke}
                                  strokeWidth={4}
                                  className="pointer-events-none"
                                />
                              </g>
                            ))}
                        </g>
                      );
                    })}

                  {/* Quick 4-point preview */}
                  {quickPlaceMode && quickPoints.length > 0 && (
                    <g>
                      <polyline
                        points={quickPoints.map(([x, y]) => `${x * 1000},${y * 1000}`).join(" ")}
                        fill="none"
                        stroke="#F59E0B"
                        strokeWidth={4}
                        strokeDasharray="6 4"
                      />
                      {quickPoints.map(([x, y], idx) => (
                        <circle
                          key={`qp-${idx}`}
                          cx={x * 1000}
                          cy={y * 1000}
                          r={10}
                          fill="#F59E0B"
                        />
                      ))}
                    </g>
                  )}
                </svg>
              </div>

              {/* Coordinate Inspector */}
              <aside className="flex flex-col justify-between rounded border border-[#1F2937] bg-[#0B0F14] p-3">
                <div>
                  <div className="flex items-center justify-between border-b border-[#1F2937] pb-2">
                    <span className="text-xs font-semibold text-[#F3F4F6]">
                      {activeSlot} Köşe Koordinatları
                    </span>
                    <span className="font-mono text-[11px] tabular-nums text-[#9CA3AF]">
                      {activePolygon.length} nokta
                    </span>
                  </div>

                  <ul className="mt-2 space-y-1.5">
                    {activePolygon.map(([x, y], idx) => (
                      <li
                        key={idx}
                        className="flex items-center justify-between rounded border border-[#1F2937] bg-[#111827] px-2.5 py-1.5 font-mono text-xs tabular-nums"
                      >
                        <span className="text-[#9CA3AF]">K{idx + 1}</span>
                        <span className="text-[#F3F4F6]">
                          ({x.toFixed(3)}, {y.toFixed(3)})
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>

                <p className="mt-3 text-[11px] leading-relaxed text-[#9CA3AF]">
                  Köşe noktalarını fare veya dokunmatik ile sürükleyin ya da{" "}
                  <strong className="text-[#F3F4F6]">4 Nokta Hızlı Yerleştir</strong> ile yeni
                  dikdörtgen çizin.
                </p>
              </aside>
            </div>
          )}
        </div>

        {/* Footer */}
        <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-[#1F2937] bg-[#0B0F14] px-4 py-3">
          <button
            type="button"
            onClick={handleReset}
            disabled={loading || saving || resetting}
            className="min-h-[44px] rounded border border-[#1F2937] bg-[#161E2E] px-4 py-2 text-xs font-medium text-[#F59E0B] transition hover:border-[#F59E0B]/50 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-[#38BDF8]"
          >
            {resetting ? "Sıfırlanıyor..." : "Varsayılana Sıfırla"}
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="min-h-[44px] rounded border border-[#1F2937] bg-[#111827] px-4 py-2 text-xs font-medium text-[#9CA3AF] transition hover:border-[#374151] hover:text-[#F3F4F6] focus-visible:outline-2 focus-visible:outline-[#38BDF8]"
            >
              İptal
            </button>
            <button
              type="button"
              onClick={handleSave}
              disabled={loading || saving || resetting || !rois}
              className="min-h-[44px] rounded border border-[#10B981]/50 bg-[#10B981]/15 px-4 py-2 text-xs font-semibold text-[#10B981] transition hover:bg-[#10B981]/25 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-[#38BDF8]"
            >
              {saving ? "Kaydediliyor..." : "Kaydet ve Uygula"}
            </button>
          </div>
        </footer>
      </div>
    </div>
  );
};

export default RoiCalibrationModal;
