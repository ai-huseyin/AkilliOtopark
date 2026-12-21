import React, { Suspense, lazy, useCallback, useEffect, useState } from "react";
import { apiClient, ApiError } from "../services/apiClient";
import type {
  AnalyticsSummaryOut,
  AnalyticsTrendsOut,
  DensityLevel,
  ExportDataset,
  ExportFormat,
  PredictionResponse,
  TrendRange,
} from "../types/analytics";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  SkeletonCard,
  useToast,
} from "../components/ui";

const OccupancyTrendChart = lazy(
  () => import("../components/analytics/OccupancyTrendChart")
);
const SpotUsageChart = lazy(
  () => import("../components/analytics/SpotUsageChart")
);

const DENSITY_BADGE_VARIANT: Record<
  DensityLevel,
  "success" | "warning" | "danger"
> = {
  DÜŞÜK: "success",
  ORTA: "warning",
  YÜKSEK: "danger",
};

function formatDateTime(iso: string | null): string {
  if (!iso) return "—";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleString("tr-TR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatDuration(seconds: number | null): string {
  if (seconds === null || Number.isNaN(seconds)) return "—";
  if (seconds < 60) return `${seconds.toFixed(0)} sn`;
  return `${Math.round(seconds / 60)} dk`;
}

export const AnalyticsPage: React.FC = () => {
  const { showToast } = useToast();

  const [summary, setSummary] = useState<AnalyticsSummaryOut | null>(null);
  const [trends, setTrends] = useState<AnalyticsTrendsOut | null>(null);
  const [prediction, setPrediction] = useState<PredictionResponse | null>(null);
  const [lastTrainedAt, setLastTrainedAt] = useState<string | null>(null);

  const [trendRange, setTrendRange] = useState<TrendRange>("1h");
  const [loading, setLoading] = useState<boolean>(true);
  const [trendsLoading, setTrendsLoading] = useState<boolean>(false);
  const [retraining, setRetraining] = useState<boolean>(false);
  const [demoStarting, setDemoStarting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const [exportDataset, setExportDataset] = useState<ExportDataset>("logs");
  const [startDate, setStartDate] = useState<string>("");
  const [endDate, setEndDate] = useState<string>("");
  const [exportingFormat, setExportingFormat] = useState<ExportFormat | null>(
    null
  );

  const fetchAllAnalytics = useCallback(
    async (activeRange: TrendRange) => {
      setError(null);
      try {
        const [summaryData, trendData, predData] = await Promise.all([
          apiClient.getAnalyticsSummary(),
          apiClient.getAnalyticsTrends(activeRange),
          apiClient.getPrediction(),
        ]);
        setSummary(summaryData);
        setTrends(trendData);
        setPrediction(predData);
        setLastTrainedAt((prev) => prev ?? predData.generated_at);
      } catch (err) {
        const msg =
          err instanceof ApiError
            ? err.detail
            : "Analitik verileri yüklenemedi";
        setError(msg);
      } finally {
        setLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    void fetchAllAnalytics(trendRange);
  }, [fetchAllAnalytics, trendRange]);

  const handleRangeChange = async (nextRange: TrendRange) => {
    setTrendRange(nextRange);
    setTrendsLoading(true);
    try {
      const trendData = await apiClient.getAnalyticsTrends(nextRange);
      setTrends(trendData);
    } catch (err) {
      showToast(
        err instanceof ApiError ? err.detail : "Trend verisi alınamadı",
        "error",
        "Trend Hatası"
      );
    } finally {
      setTrendsLoading(false);
    }
  };

  const handleRetrain = async () => {
    setRetraining(true);
    try {
      const res = await apiClient.retrainModel();
      setLastTrainedAt(res.retrained_at);
      const updatedPred = await apiClient.getPrediction();
      setPrediction(updatedPred);
      showToast(
        `${res.sample_count} örnek ile güncellendi (MAE: ${res.train_mae.toFixed(3)}).`,
        "success",
        "Model Yeniden Eğitildi"
      );
    } catch (err) {
      showToast(
        err instanceof ApiError
          ? err.detail
          : "Model yeniden eğitilemedi (yetki tokenı gerekebilir)",
        "error",
        "Eğitim Başarısız"
      );
    } finally {
      setRetraining(false);
    }
  };

  const handleStartDemoMode = async () => {
    if (demoStarting) return;
    setDemoStarting(true);
    try {
      await apiClient.toggleDemoMode(true);
      showToast(
        "Örnek telemetri ve park verileri üretiliyor.",
        "success",
        "Demo Modu Başlatıldı"
      );
      await fetchAllAnalytics(trendRange);
    } catch (err) {
      showToast(
        err instanceof ApiError ? err.detail : "Demo modu başlatılamadı",
        "error",
        "Demo Modu Hatası"
      );
    } finally {
      setDemoStarting(false);
    }
  };

  const handleExport = async (format: ExportFormat) => {
    if (startDate && endDate && startDate > endDate) {
      showToast(
        "Başlangıç tarihi bitiş tarihinden büyük olamaz.",
        "warning",
        "Geçersiz Tarih Aralığı"
      );
      return;
    }

    setExportingFormat(format);
    try {
      const { blob, filename } = await apiClient.downloadAnalyticsExport({
        format,
        dataset: exportDataset,
        startDate: startDate || undefined,
        endDate: endDate || undefined,
      });

      const objectUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(objectUrl);

      showToast(
        `${filename} dosyası indirildi.`,
        "success",
        "Dışa Aktarma Tamamlandı"
      );
    } catch (err) {
      showToast(
        err instanceof ApiError ? err.detail : "Veri dışa aktarılamadı",
        "error",
        "Dışa Aktarma Hatası"
      );
    } finally {
      setExportingFormat(null);
    }
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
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

  if (error || !summary) {
    return (
      <ErrorState
        title="Analitik Verileri Alınamadı"
        message={error ?? "Sunucu ile bağlantı kurulamadı."}
        onRetry={() => {
          setLoading(true);
          void fetchAllAnalytics(trendRange);
        }}
      />
    );
  }

  const hasParkingRecords =
    summary.total_events > 0 || summary.snapshot_count > 0;

  return (
    <div className="space-y-4">
      {/* KPI Summary Row */}
      <section
        aria-label="Analitik özet göstergeleri"
        className="grid grid-cols-2 gap-3 lg:grid-cols-4"
      >
        <Card>
          <p className="text-xs font-medium text-[#9CA3AF]">Toplam Park Olayı</p>
          <p className="mt-1.5 font-mono text-2xl font-semibold tabular-nums text-[#F3F4F6]">
            {summary.total_events}
          </p>
        </Card>

        <Card>
          <p className="text-xs font-medium text-[#9CA3AF]">Giriş / Çıkış</p>
          <p className="mt-1.5 font-mono text-2xl font-semibold tabular-nums text-[#38BDF8]">
            {summary.enter_events}
            <span className="text-sm font-normal text-[#9CA3AF]">
              {" / "}
              {summary.exit_events}
            </span>
          </p>
        </Card>

        <Card>
          <p className="text-xs font-medium text-[#9CA3AF]">Ort. Kalış Süresi</p>
          <p className="mt-1.5 font-mono text-2xl font-semibold tabular-nums text-[#10B981]">
            {formatDuration(summary.avg_duration_seconds)}
          </p>
        </Card>

        <Card>
          <p className="text-xs font-medium text-[#9CA3AF]">Telemetri Kaydı</p>
          <p className="mt-1.5 font-mono text-2xl font-semibold tabular-nums text-[#F59E0B]">
            {summary.snapshot_count}
          </p>
        </Card>
      </section>

      {/* Empty State when no records exist */}
      {!hasParkingRecords ? (
        <Card>
          <EmptyState
            title="Henüz Yeterli Park Kaydı Yok"
            description="Henüz yeterli park kaydı yok; Demo Modunu başlatarak örnek veri üretebilirsiniz."
            actionLabel={demoStarting ? "Başlatılıyor..." : "Demo Modunu Başlat"}
            onAction={() => void handleStartDemoMode()}
          />
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
          <div className="xl:col-span-7">
            <Suspense fallback={<SkeletonCard lines={6} />}>
              <OccupancyTrendChart
                points={trends?.points ?? []}
                range={trendRange}
                onRangeChange={(next) => void handleRangeChange(next)}
                loading={trendsLoading}
              />
            </Suspense>
          </div>

          <div className="xl:col-span-5">
            <Suspense fallback={<SkeletonCard lines={6} />}>
              <SpotUsageChart spots={summary.spots} />
            </Suspense>
          </div>
        </div>
      )}

      {/* ML Forecast & Export Row */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        {/* ML Yoğunluk Tahmin Paneli */}
        <Card className="xl:col-span-7">
          <CardHeader
            title="ML Yoğunluk Tahmin Paneli"
            subtitle={
              prediction
                ? `Mod: ${
                    prediction.model_mode === "trained"
                      ? "Eğitilmiş Model"
                      : "Soğuk Başlangıç"
                  } · ${prediction.sample_count} örnek · Son güncelleme: ${formatDateTime(
                    lastTrainedAt
                  )}`
                : "1-2 saatlik doluluk tahmini"
            }
            action={
              <Button
                variant="secondary"
                size="sm"
                loading={retraining}
                onClick={() => void handleRetrain()}
              >
                Modeli Yeniden Eğit
              </Button>
            }
          />

          {prediction && prediction.predictions.length > 0 ? (
            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
              {prediction.predictions.map((item) => (
                <div
                  key={item.horizon_hours}
                  className="rounded-lg border border-[#1F2937] bg-[#0B0F19] p-3.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
                      +{item.horizon_hours} Saat Tahmini
                    </span>
                    <Badge
                      variant={DENSITY_BADGE_VARIANT[item.density_level]}
                      dot
                    >
                      {item.density_level}
                    </Badge>
                  </div>

                  <div className="mt-2 flex items-baseline justify-between">
                    <p className="font-mono text-2xl font-semibold tabular-nums text-[#F3F4F6]">
                      {item.predicted_occupied_count}
                      <span className="text-sm font-normal text-[#9CA3AF]">
                        {" "}
                        / 4
                      </span>
                    </p>
                    <p className="font-mono text-lg font-semibold tabular-nums text-[#38BDF8]">
                      %{item.occupancy_percent.toFixed(0)}
                    </p>
                  </div>

                  <div className="mt-2 flex items-center justify-between text-xs text-[#9CA3AF]">
                    <span>%90 Güven Aralığı</span>
                    <span className="font-mono tabular-nums text-[#F3F4F6]">
                      %{item.confidence_interval.low_percent.toFixed(0)} – %
                      {item.confidence_interval.high_percent.toFixed(0)}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="mt-4">
              <EmptyState
                title="Tahmin Verisi Yok"
                description="ML tahmin modeli henüz sonuç üretmedi."
              />
            </div>
          )}
        </Card>

        {/* Veri Dışa Aktarma Paneli */}
        <Card className="xl:col-span-5">
          <CardHeader
            title="Veri Dışa Aktarma (CSV / JSON)"
            subtitle="Tarih aralığı filtresi ve CSV formül enjeksiyon korumalı indirme"
          />

          <div className="mt-4 space-y-3">
            <div>
              <label
                htmlFor="export-dataset"
                className="mb-1 block text-xs font-medium text-[#9CA3AF]"
              >
                Veri Seti
              </label>
              <select
                id="export-dataset"
                value={exportDataset}
                onChange={(e) =>
                  setExportDataset(e.target.value as ExportDataset)
                }
                className="w-full rounded-lg border border-[#1F2937] bg-[#0B0F19] px-3 py-2 text-sm text-[#F3F4F6] focus:border-[#38BDF8] focus:outline-none"
              >
                <option value="logs">Park Olayları (OccupancyLog)</option>
                <option value="snapshots">
                  Telemetri Anlık Görüntüleri (TelemetrySnapshot)
                </option>
              </select>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="export-start-date"
                  className="mb-1 block text-xs font-medium text-[#9CA3AF]"
                >
                  Başlangıç Tarihi
                </label>
                <input
                  id="export-start-date"
                  type="date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                  className="w-full rounded-lg border border-[#1F2937] bg-[#0B0F19] px-3 py-2 font-mono text-xs text-[#F3F4F6] focus:border-[#38BDF8] focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="export-end-date"
                  className="mb-1 block text-xs font-medium text-[#9CA3AF]"
                >
                  Bitiş Tarihi
                </label>
                <input
                  id="export-end-date"
                  type="date"
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                  className="w-full rounded-lg border border-[#1F2937] bg-[#0B0F19] px-3 py-2 font-mono text-xs text-[#F3F4F6] focus:border-[#38BDF8] focus:outline-none"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-1">
              <Button
                variant="primary"
                size="sm"
                loading={exportingFormat === "csv"}
                disabled={exportingFormat !== null}
                onClick={() => void handleExport("csv")}
              >
                CSV İndir
              </Button>
              <Button
                variant="secondary"
                size="sm"
                loading={exportingFormat === "json"}
                disabled={exportingFormat !== null}
                onClick={() => void handleExport("json")}
              >
                JSON İndir
              </Button>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
};

export default AnalyticsPage;
