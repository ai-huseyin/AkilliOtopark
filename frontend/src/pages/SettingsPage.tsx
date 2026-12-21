import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  apiClient,
  clearApiToken,
  getApiToken,
  setApiToken,
} from "../services/apiClient";
import type { WsConnectionStatus } from "../hooks/useTelemetrySocket";
import type {
  CameraSourceType,
  HardwareMode,
  SerialPortOut,
  UiDensity,
} from "../types/settings";
import type { DashboardStateOut } from "../types/telemetry";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  ErrorState,
  Skeleton,
  useToast,
} from "../components/ui";

export interface SettingsPageProps {
  telemetry: DashboardStateOut | null;
  wsStatus: WsConnectionStatus;
  onOpenRoi: () => void;
  onRefreshTelemetry: () => Promise<void>;
}

const CAMERA_SOURCE_OPTIONS: Array<{
  value: CameraSourceType;
  label: string;
  hint: string;
}> = [
  {
    value: "ip_webcam",
    label: "IP Webcam (MJPEG/HTTP)",
    hint: "http://192.168.1.42:8080/video",
  },
  {
    value: "rtsp",
    label: "RTSP Akışı",
    hint: "rtsp://192.168.1.42:554/stream1",
  },
  {
    value: "usb",
    label: "Sanal USB (DroidCam / Iriun)",
    hint: "0",
  },
  {
    value: "demo",
    label: "Demo Simülasyon",
    hint: "",
  },
];

const BAUDRATE_OPTIONS = [1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200];

const WS_BADGE_MAP: Record<
  WsConnectionStatus,
  { label: string; variant: "success" | "warning" | "danger" | "neutral" }
> = {
  connected: { label: "WS Bağlı", variant: "success" },
  connecting: { label: "WS Bağlanıyor", variant: "warning" },
  disconnected: { label: "WS Kopuk", variant: "danger" },
  error: { label: "WS Hatası", variant: "danger" },
};

function validateCameraInputClient(
  sourceType: CameraSourceType,
  sourceUrl: string
): { valid: boolean; message: string } {
  const trimmed = sourceUrl.trim();
  if (sourceType === "demo") {
    return { valid: true, message: "Demo simülasyon kaynağı hazır." };
  }
  if (sourceType === "usb") {
    if (!trimmed) {
      return { valid: true, message: "Varsayılan USB indeksi (0) kullanılacak." };
    }
    if (!/^\d+$/.test(trimmed)) {
      return { valid: false, message: "USB cihaz indeksi 0 ile 4 arasında tam sayı olmalıdır." };
    }
    const idx = Number(trimmed);
    if (idx < 0 || idx > 4) {
      return { valid: false, message: "USB cihaz indeksi 0..4 aralığında olmalıdır." };
    }
    return { valid: true, message: `USB/Sanal kamera indeksi #${idx} geçerli.` };
  }
  if (!trimmed) {
    return { valid: false, message: "Kamera akış URL'si boş bırakılamaz." };
  }
  if (sourceType === "ip_webcam" && !/^https?:\/\//i.test(trimmed)) {
    return { valid: false, message: "IP Webcam URL'si http:// veya https:// ile başlamalıdır." };
  }
  if (sourceType === "rtsp" && !/^rtsp:\/\//i.test(trimmed)) {
    return { valid: false, message: "RTSP URL'si rtsp:// ile başlamalıdır." };
  }
  if (/169\.254\.169\.254|metadata\.google\.internal/i.test(trimmed)) {
    return {
      valid: false,
      message: "Güvenlik engeli (SSRF): Bulut metadata adreslerine erişim yasaktır.",
    };
  }
  return { valid: true, message: "URL sözdizimi uygun. Sunucu doğrulamasına hazır." };
}

export const SettingsPage: React.FC<SettingsPageProps> = ({
  telemetry,
  wsStatus,
  onOpenRoi,
  onRefreshTelemetry,
}) => {
  const { showToast } = useToast();

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Camera state
  const [cameraSourceType, setCameraSourceType] = useState<CameraSourceType>("demo");
  const [cameraSourceUrl, setCameraSourceUrl] = useState("");
  const [cameraBackendError, setCameraBackendError] = useState<string | null>(null);
  const [cameraValidInfo, setCameraValidInfo] = useState<string | null>(null);
  const [cameraValidating, setCameraValidating] = useState(false);
  const [cameraSaving, setCameraSaving] = useState(false);

  // Hardware state
  const [hardwareMode, setHardwareMode] = useState<HardwareMode>("simulated");
  const [serialPorts, setSerialPorts] = useState<SerialPortOut[]>([]);
  const [arduinoPort, setArduinoPort] = useState("COM3");
  const [arduinoBaudrate, setArduinoBaudrate] = useState(9600);
  const [ultrasonicCm, setUltrasonicCm] = useState(15);
  const [buzzerEnabled, setBuzzerEnabled] = useState(true);
  const [portsRefreshing, setPortsRefreshing] = useState(false);
  const [hardwareSaving, setHardwareSaving] = useState(false);

  // Vision & thresholds state
  const [occupancyThreshold, setOccupancyThreshold] = useState(0.22);
  const [debounceFrames, setDebounceFrames] = useState(5);
  const [analysisFps, setAnalysisFps] = useState(12);
  const [visionSaving, setVisionSaving] = useState(false);

  // Profile, access & appearance
  const [uiDensity, setUiDensity] = useState<UiDensity>("comfortable");
  const [densitySaving, setDensitySaving] = useState(false);
  const [tokenInput, setTokenInput] = useState(() => getApiToken() ?? "");
  const [hasToken, setHasToken] = useState(() => Boolean(getApiToken()));

  const loadAllSettings = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [settingsRes, portsRes] = await Promise.all([
        apiClient.getSettings(),
        apiClient.getHardwarePorts(),
      ]);

      const map = new Map<string, string>(
        settingsRes.items.map((item) => [item.key, item.value])
      );

      const srcType = map.get("camera_source_type");
      if (
        srcType === "ip_webcam" ||
        srcType === "rtsp" ||
        srcType === "usb" ||
        srcType === "demo"
      ) {
        setCameraSourceType(srcType);
      }
      setCameraSourceUrl(map.get("camera_source_url") ?? "");

      const occ = Number(map.get("occupancy_threshold"));
      if (Number.isFinite(occ) && occ >= 0.05 && occ <= 0.95) {
        setOccupancyThreshold(occ);
      }
      const deb = Number(map.get("debounce_frames"));
      if (Number.isFinite(deb) && deb >= 1 && deb <= 30) {
        setDebounceFrames(deb);
      }
      const fps = Number(map.get("camera_analysis_fps"));
      if (Number.isFinite(fps) && fps >= 1 && fps <= 30) {
        setAnalysisFps(fps);
      }
      const density = map.get("ui_density");
      if (density === "compact" || density === "comfortable") {
        setUiDensity(density);
      }

      setSerialPorts(portsRes.ports);
      setHardwareMode(portsRes.mode);
      setArduinoPort(
        portsRes.current_port && portsRes.current_port !== "SIMULATED"
          ? portsRes.current_port
          : portsRes.ports[0]?.device ?? "COM3"
      );
      setArduinoBaudrate(portsRes.current_baudrate || 9600);
      setUltrasonicCm(portsRes.ultrasonic_threshold_cm ?? 15);
      setBuzzerEnabled(portsRes.buzzer_enabled ?? true);
    } catch (err) {
      setLoadError(
        err instanceof Error ? err.message : "Sistem ayarları yüklenemedi"
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAllSettings();
  }, [loadAllSettings]);

  const clientCameraCheck = useMemo(
    () => validateCameraInputClient(cameraSourceType, cameraSourceUrl),
    [cameraSourceType, cameraSourceUrl]
  );

  const handleValidateCamera = async () => {
    setCameraBackendError(null);
    setCameraValidInfo(null);
    setCameraValidating(true);
    try {
      const res = await apiClient.validateCameraSource(
        cameraSourceType,
        cameraSourceUrl.trim()
      );
      setCameraValidInfo(res.message);
      showToast(res.message, "success", "Kamera Doğrulama");
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.detail
          : err instanceof Error
            ? err.message
            : "Kamera kaynağı doğrulanamadı";
      setCameraBackendError(msg);
      showToast(msg, "error", "Doğrulama Hatası");
    } finally {
      setCameraValidating(false);
    }
  };

  const handleSwitchCamera = async (e: React.FormEvent) => {
    e.preventDefault();
    setCameraBackendError(null);
    setCameraValidInfo(null);
    setCameraSaving(true);
    try {
      const res = await apiClient.switchCameraSource(
        cameraSourceType,
        cameraSourceType === "demo" ? "" : cameraSourceUrl.trim()
      );
      setCameraValidInfo(
        `Aktif kaynak: ${res.source_type} (${res.resolution} @ ${res.target_fps} FPS)`
      );
      showToast(
        `Kamera kaynağı '${res.source_type}' olarak güncellendi.`,
        "success",
        "Kamera Yönetimi"
      );
      await onRefreshTelemetry();
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.detail
          : err instanceof Error
            ? err.message
            : "Kamera kaynağı değiştirilemedi";
      setCameraBackendError(msg);
      showToast(msg, "error", "Kamera Hatası");
    } finally {
      setCameraSaving(false);
    }
  };

  const handleRefreshPorts = async () => {
    setPortsRefreshing(true);
    try {
      const portsRes = await apiClient.getHardwarePorts();
      setSerialPorts(portsRes.ports);
      if (portsRes.ports.length > 0 && !arduinoPort) {
        setArduinoPort(portsRes.ports[0].device);
      }
      showToast(
        `${portsRes.ports.length} seri port tarandı.`,
        "info",
        "Seri Portlar"
      );
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Seri portlar listelenemedi",
        "error"
      );
    } finally {
      setPortsRefreshing(false);
    }
  };

  const handleSaveHardware = async (e: React.FormEvent) => {
    e.preventDefault();
    setHardwareSaving(true);
    try {
      const res = await apiClient.configureHardware({
        mode: hardwareMode,
        port: hardwareMode === "simulated" ? "SIMULATED" : arduinoPort.trim(),
        baudrate: arduinoBaudrate,
        ultrasonic_threshold_cm: ultrasonicCm,
        buzzer_enabled: buzzerEnabled,
      });
      showToast(res.message, "success", "Donanım Yapılandırması");
      await onRefreshTelemetry();
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.detail
          : err instanceof Error
            ? err.message
            : "Donanım ayarları kaydedilemedi";
      showToast(msg, "error", "Donanım Hatası");
    } finally {
      setHardwareSaving(false);
    }
  };

  const handleSaveVision = async (e: React.FormEvent) => {
    e.preventDefault();
    setVisionSaving(true);
    try {
      await apiClient.updateSettings([
        {
          key: "occupancy_threshold",
          value: occupancyThreshold.toFixed(2),
          value_type: "float",
        },
        {
          key: "debounce_frames",
          value: String(Math.round(debounceFrames)),
          value_type: "int",
        },
        {
          key: "camera_analysis_fps",
          value: String(Math.round(analysisFps)),
          value_type: "int",
        },
      ]);
      showToast(
        "Görüntü işleme eşikleri kaydedildi ve canlıya alındı.",
        "success",
        "Vision Ayarları"
      );
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.detail
          : err instanceof Error
            ? err.message
            : "Vision ayarları kaydedilemedi";
      showToast(msg, "error", "Doğrulama Hatası");
    } finally {
      setVisionSaving(false);
    }
  };

  const handleDensityChange = async (nextDensity: UiDensity) => {
    setUiDensity(nextDensity);
    setDensitySaving(true);
    try {
      await apiClient.updateSettings([
        { key: "ui_density", value: nextDensity, value_type: "string" },
      ]);
      showToast(
        `Görünüm '${nextDensity === "compact" ? "Kompakt" : "Geniş"}' olarak kaydedildi.`,
        "success",
        "Görünüm Tercihi"
      );
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Görünüm tercihi kaydedilemedi",
        "error"
      );
    } finally {
      setDensitySaving(false);
    }
  };

  const handleSaveToken = () => {
    const clean = tokenInput.trim();
    if (!clean) {
      clearApiToken();
      setHasToken(false);
      showToast("API Token oturumdan temizlendi.", "info", "Erişim");
      return;
    }
    setApiToken(clean);
    setHasToken(true);
    showToast("API Token oturuma kaydedildi.", "success", "Erişim");
  };

  const handleClearToken = () => {
    clearApiToken();
    setTokenInput("");
    setHasToken(false);
    showToast("API Token temizlendi.", "info", "Erişim");
  };

  if (loading) {
    return (
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Skeleton className="h-80 w-full" />
        <Skeleton className="h-80 w-full" />
        <Skeleton className="h-72 w-full" />
        <Skeleton className="h-72 w-full" />
      </div>
    );
  }

  if (loadError) {
    return (
      <ErrorState
        title="Sistem Ayarları Yüklenemedi"
        message={loadError}
        onRetry={() => void loadAllSettings()}
      />
    );
  }

  const wsBadge = WS_BADGE_MAP[wsStatus];
  const cardPaddingClass = uiDensity === "compact" ? "space-y-3" : "space-y-4";

  return (
    <div className={cardPaddingClass}>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* 1. Kamera Kaynağı Yönetim Kartı */}
        <Card>
          <CardHeader
            title="Kamera Kaynağı Yönetimi"
            subtitle="IP Webcam, RTSP, Sanal USB veya Demo kaynağına anında geçiş"
            action={
              <Badge
                variant={telemetry?.camera_connected ? "success" : "warning"}
                dot
              >
                {telemetry?.camera_connected ? "Akış Aktif" : "Bağlantı Bekliyor"}
              </Badge>
            }
          />

          <form onSubmit={handleSwitchCamera} className="mt-4 space-y-3.5 text-xs">
            <div>
              <label
                htmlFor="camera-source-type"
                className="mb-1.5 block font-medium text-[#D1D5DB]"
              >
                Kamera Kaynak Tipi
              </label>
              <select
                id="camera-source-type"
                value={cameraSourceType}
                onChange={(e) => {
                  const next = e.target.value as CameraSourceType;
                  setCameraSourceType(next);
                  setCameraBackendError(null);
                  setCameraValidInfo(null);
                }}
                className="w-full rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2 text-xs text-[#F3F4F6] focus:border-[#3B82F6] focus:outline-none"
              >
                {CAMERA_SOURCE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="camera-source-url"
                className="mb-1.5 block font-medium text-[#D1D5DB]"
              >
                {cameraSourceType === "usb"
                  ? "USB / Sanal Kamera İndeksi (0–4)"
                  : "Kamera Akış URL'si"}
              </label>
              <input
                id="camera-source-url"
                type="text"
                disabled={cameraSourceType === "demo"}
                value={cameraSourceType === "demo" ? "" : cameraSourceUrl}
                onChange={(e) => {
                  setCameraSourceUrl(e.target.value);
                  setCameraBackendError(null);
                  setCameraValidInfo(null);
                }}
                placeholder={
                  CAMERA_SOURCE_OPTIONS.find((o) => o.value === cameraSourceType)
                    ?.hint || "Demo modunda URL gerekmez"
                }
                className="w-full rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2 font-mono text-xs text-[#F3F4F6] placeholder-[#4B5563] focus:border-[#3B82F6] focus:outline-none disabled:cursor-not-allowed disabled:opacity-50"
              />
              <p
                className={`mt-1.5 text-[11px] ${
                  clientCameraCheck.valid ? "text-[#9CA3AF]" : "text-[#F59E0B]"
                }`}
              >
                {clientCameraCheck.message}
              </p>
            </div>

            {cameraBackendError && (
              <div
                role="alert"
                className="rounded border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-[11px] text-[#FCA5A5]"
              >
                {cameraBackendError}
              </div>
            )}

            {cameraValidInfo && !cameraBackendError && (
              <div className="rounded border border-[#10B981]/40 bg-[#10B981]/10 px-3 py-2 text-[11px] text-[#6EE7B7]">
                {cameraValidInfo}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2 pt-1">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                loading={cameraValidating}
                disabled={!clientCameraCheck.valid || cameraSaving}
                onClick={() => void handleValidateCamera()}
              >
                URL Doğrula
              </Button>
              <Button
                type="submit"
                variant="primary"
                size="sm"
                loading={cameraSaving}
                disabled={!clientCameraCheck.valid}
              >
                Kaynağı Uygula
              </Button>
              <span className="ml-auto font-mono text-[11px] text-[#6B7280]">
                Aktif: {telemetry?.camera_source_type ?? cameraSourceType}
              </span>
            </div>

            {/* 3 Adımlı Telefon Kamerası Kurulum Rehberi */}
            <div className="rounded border border-[#1F2937] bg-[#0B0F14] p-3">
              <p className="font-semibold text-[#E5E7EB]">
                Telefon Kamerası Kurulum Rehberi (3 Adım)
              </p>
              <ol className="mt-1.5 list-inside list-decimal space-y-1 text-[11px] text-[#9CA3AF]">
                <li>
                  Telefonunuzda <span className="text-[#D1D5DB]">IP Webcam</span>{" "}
                  veya <span className="text-[#D1D5DB]">DroidCam / Iriun</span>{" "}
                  uygulamasını başlatın.
                </li>
                <li>
                  Telefon ve bilgisayarın aynı Wi-Fi ağında (veya USB bağlantısında)
                  olduğunu doğrulayın.
                </li>
                <li>
                  URL&apos;yi (<span className="font-mono">http://192.168.x.x:8080/video</span>)
                  veya USB indeksini (<span className="font-mono">0–4</span>)
                  girip <span className="text-[#D1D5DB]">Kaynağı Uygula</span>&apos;ya
                  basın.
                </li>
              </ol>
            </div>
          </form>
        </Card>

        {/* 2. Arduino & Donanım Ayarları Kartı */}
        <Card>
          <CardHeader
            title="Arduino & Donanım Ayarları"
            subtitle="Seri port, baudrate, HC-SR04 eşiği ve buzzer kontrolü"
            action={
              <Badge
                variant={hardwareMode === "serial" ? "info" : "neutral"}
                dot
              >
                {hardwareMode === "serial" ? "Gerçek Arduino" : "Simülatör"}
              </Badge>
            }
          />

          <form onSubmit={handleSaveHardware} className="mt-4 space-y-3.5 text-xs">
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setHardwareMode("simulated")}
                className={`rounded border px-3 py-2 text-left transition-colors ${
                  hardwareMode === "simulated"
                    ? "border-[#3B82F6] bg-[#3B82F6]/15 text-[#F3F4F6]"
                    : "border-[#1F2937] bg-[#0B0F14] text-[#9CA3AF] hover:border-[#374151]"
                }`}
              >
                <div className="font-semibold">Simülatör Modu</div>
                <div className="text-[11px] text-[#9CA3AF]">
                  Donanımsız test ve demo
                </div>
              </button>
              <button
                type="button"
                onClick={() => setHardwareMode("serial")}
                className={`rounded border px-3 py-2 text-left transition-colors ${
                  hardwareMode === "serial"
                    ? "border-[#3B82F6] bg-[#3B82F6]/15 text-[#F3F4F6]"
                    : "border-[#1F2937] bg-[#0B0F14] text-[#9CA3AF] hover:border-[#374151]"
                }`}
              >
                <div className="font-semibold">Gerçek Arduino</div>
                <div className="text-[11px] text-[#9CA3AF]">
                  USB seri port (UNO R3)
                </div>
              </button>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <div className="mb-1.5 flex items-center justify-between">
                  <label
                    htmlFor="arduino-port-select"
                    className="font-medium text-[#D1D5DB]"
                  >
                    Seri Port
                  </label>
                  <button
                    type="button"
                    onClick={() => void handleRefreshPorts()}
                    disabled={portsRefreshing}
                    className="text-[11px] text-[#60A5FA] hover:underline disabled:opacity-50"
                  >
                    {portsRefreshing ? "Taranıyor..." : "Portları Yenile"}
                  </button>
                </div>
                {serialPorts.length > 0 ? (
                  <select
                    id="arduino-port-select"
                    value={arduinoPort}
                    disabled={hardwareMode === "simulated"}
                    onChange={(e) => setArduinoPort(e.target.value)}
                    className="w-full rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2 font-mono text-xs text-[#F3F4F6] focus:border-[#3B82F6] focus:outline-none disabled:opacity-50"
                  >
                    {serialPorts.map((p) => (
                      <option key={p.device} value={p.device}>
                        {p.device} — {p.description || "Seri Cihaz"}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    id="arduino-port-select"
                    type="text"
                    value={arduinoPort}
                    disabled={hardwareMode === "simulated"}
                    onChange={(e) => setArduinoPort(e.target.value)}
                    placeholder="COM3 veya /dev/ttyUSB0"
                    className="w-full rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2 font-mono text-xs text-[#F3F4F6] focus:border-[#3B82F6] focus:outline-none disabled:opacity-50"
                  />
                )}
              </div>

              <div>
                <label
                  htmlFor="arduino-baudrate"
                  className="mb-1.5 block font-medium text-[#D1D5DB]"
                >
                  Baudrate
                </label>
                <select
                  id="arduino-baudrate"
                  value={arduinoBaudrate}
                  onChange={(e) => setArduinoBaudrate(Number(e.target.value))}
                  className="w-full rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2 font-mono text-xs text-[#F3F4F6] focus:border-[#3B82F6] focus:outline-none"
                >
                  {BAUDRATE_OPTIONS.map((rate) => (
                    <option key={rate} value={rate}>
                      {rate} bps
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <label
                  htmlFor="ultrasonic-threshold"
                  className="font-medium text-[#D1D5DB]"
                >
                  HC-SR04 Tetikleme Mesafesi
                </label>
                <span className="font-mono text-[#60A5FA]">{ultrasonicCm} cm</span>
              </div>
              <input
                id="ultrasonic-threshold"
                type="range"
                min={2}
                max={100}
                step={0.5}
                value={ultrasonicCm}
                onChange={(e) => setUltrasonicCm(Number(e.target.value))}
                className="w-full accent-[#3B82F6]"
              />
            </div>

            <div className="flex items-center justify-between rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2.5">
              <div>
                <div className="font-medium text-[#F3F4F6]">Buzzer Sesli Uyarı</div>
                <div className="text-[11px] text-[#9CA3AF]">
                  Bariyer açılışında ve dolu kapasite uyarısında ses çal
                </div>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={buzzerEnabled}
                onClick={() => setBuzzerEnabled((prev) => !prev)}
                className={`rounded-full px-3 py-1 font-mono text-[11px] font-semibold transition-colors ${
                  buzzerEnabled
                    ? "bg-[#10B981]/20 text-[#10B981] border border-[#10B981]/40"
                    : "bg-[#1F2937] text-[#9CA3AF] border border-[#374151]"
                }`}
              >
                {buzzerEnabled ? "AÇIK" : "KAPALI"}
              </button>
            </div>

            <div className="flex items-center justify-between pt-1">
              <span className="font-mono text-[11px] text-[#6B7280]">
                Durum: {telemetry?.hardware_connected ? "Bağlı" : "Hazır"}
              </span>
              <Button type="submit" variant="primary" size="sm" loading={hardwareSaving}>
                Donanım Ayarlarını Uygula
              </Button>
            </div>
          </form>
        </Card>

        {/* 3. Vision & Sistem Eşikleri Kartı */}
        <Card>
          <CardHeader
            title="Vision & Sistem Eşikleri"
            subtitle="Doluluk algılama hassasiyeti, debounce ve analiz hızı"
          />

          <form onSubmit={handleSaveVision} className="mt-4 space-y-4 text-xs">
            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <label
                  htmlFor="occupancy-threshold"
                  className="font-medium text-[#D1D5DB]"
                >
                  Doluluk Algılama Eşiği (occupancy_threshold)
                </label>
                <span className="font-mono text-[#60A5FA]">
                  {occupancyThreshold.toFixed(2)}
                </span>
              </div>
              <input
                id="occupancy-threshold"
                type="range"
                min={0.05}
                max={0.95}
                step={0.01}
                value={occupancyThreshold}
                onChange={(e) => setOccupancyThreshold(Number(e.target.value))}
                className="w-full accent-[#3B82F6]"
              />
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="debounce-frames"
                  className="mb-1.5 block font-medium text-[#D1D5DB]"
                >
                  Kararlılık Penceresi (debounce_frames)
                </label>
                <input
                  id="debounce-frames"
                  type="number"
                  min={1}
                  max={30}
                  value={debounceFrames}
                  onChange={(e) => setDebounceFrames(Number(e.target.value))}
                  className="w-full rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2 font-mono text-xs text-[#F3F4F6] focus:border-[#3B82F6] focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="analysis-fps"
                  className="mb-1.5 block font-medium text-[#D1D5DB]"
                >
                  Maksimum Analiz FPS
                </label>
                <input
                  id="analysis-fps"
                  type="number"
                  min={1}
                  max={30}
                  value={analysisFps}
                  onChange={(e) => setAnalysisFps(Number(e.target.value))}
                  className="w-full rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2 font-mono text-xs text-[#F3F4F6] focus:border-[#3B82F6] focus:outline-none"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <Button type="button" variant="secondary" size="sm" onClick={onOpenRoi}>
                ROI Kalibrasyon Editörünü Aç
              </Button>
              <Button type="submit" variant="primary" size="sm" loading={visionSaving}>
                Eşikleri Kaydet
              </Button>
            </div>
          </form>
        </Card>

        {/* 4. Profil, Erişim ve Görünüm Kartı */}
        <Card>
          <CardHeader
            title="Profil, Erişim ve Görünüm"
            subtitle="Operatör oturumu, API token ve arayüz yoğunluğu"
            action={
              <Badge variant={wsBadge.variant} dot>
                {wsBadge.label}
              </Badge>
            }
          />

          <div className="mt-4 space-y-3.5 text-xs">
            <div className="flex items-center justify-between rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2.5">
              <div>
                <div className="font-semibold text-[#F3F4F6]">SCADA Operatörü</div>
                <div className="text-[11px] text-[#9CA3AF]">
                  Rol: Sistem Yöneticisi • Kapasite: {telemetry?.total_capacity ?? 4} Park
                </div>
              </div>
              <Badge variant={hasToken ? "success" : "warning"}>
                {hasToken ? "Token Aktif" : "Token Yok"}
              </Badge>
            </div>

            <div>
              <label
                htmlFor="api-token-input"
                className="mb-1.5 block font-medium text-[#D1D5DB]"
              >
                API Erişim Anahtarı (Bearer Token)
              </label>
              <div className="flex gap-2">
                <input
                  id="api-token-input"
                  type="password"
                  value={tokenInput}
                  onChange={(e) => setTokenInput(e.target.value)}
                  placeholder="API token girin..."
                  className="min-w-0 flex-1 rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2 font-mono text-xs text-[#F3F4F6] placeholder-[#4B5563] focus:border-[#3B82F6] focus:outline-none"
                />
                <Button type="button" variant="secondary" size="sm" onClick={handleSaveToken}>
                  Kaydet
                </Button>
                {hasToken && (
                  <Button type="button" variant="ghost" size="sm" onClick={handleClearToken}>
                    Temizle
                  </Button>
                )}
              </div>
            </div>

            <div className="flex items-center justify-between rounded border border-[#1F2937] bg-[#0B0F14] px-3 py-2.5">
              <div>
                <div className="font-medium text-[#F3F4F6]">Görünüm Yoğunluğu</div>
                <div className="text-[11px] text-[#9CA3AF]">
                  Panel aralığı ve kart yerleşimi tercihi
                </div>
              </div>
              <div className="flex gap-1.5">
                <Button
                  type="button"
                  size="sm"
                  disabled={densitySaving}
                  variant={uiDensity === "comfortable" ? "primary" : "secondary"}
                  onClick={() => void handleDensityChange("comfortable")}
                >
                  Geniş
                </Button>
                <Button
                  type="button"
                  size="sm"
                  disabled={densitySaving}
                  variant={uiDensity === "compact" ? "primary" : "secondary"}
                  onClick={() => void handleDensityChange("compact")}
                >
                  Kompakt
                </Button>
              </div>
            </div>

            <div className="flex items-center justify-between border-t border-[#1F2937] pt-3 font-mono text-[11px] text-[#6B7280]">
              <span>AI-PARK SCADA v0.1.0</span>
              <span>Mod: {telemetry?.demo_mode ? "Demo" : "Canlı"}</span>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
};
