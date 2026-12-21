import React, { useEffect, useMemo, useState } from "react";
import { apiClient, getApiBaseUrl } from "../../services/apiClient";
import { Badge, Button, Card, CardHeader, ErrorState, Skeleton, useToast } from "../ui";

export interface LiveFeedPanelProps {
  sourceType: string;
  cameraConnected: boolean;
  demoMode: boolean;
  fps: number;
  onOpenRoi: () => void;
}

const SOURCE_LABELS: Record<string, string> = {
  ip_webcam: "IP Webcam",
  rtsp: "RTSP Akışı",
  usb: "USB Kamera",
  demo: "Demo Simülasyon",
};

export const LiveFeedPanel: React.FC<LiveFeedPanelProps> = ({
  sourceType,
  cameraConnected,
  demoMode,
  fps,
  onOpenRoi,
}) => {
  const { showToast } = useToast();
  const [showOverlay, setShowOverlay] = useState<boolean>(true);
  const [streamKey, setStreamKey] = useState<number>(0);
  const [imgLoaded, setImgLoaded] = useState<boolean>(false);
  const [imgError, setImgError] = useState<boolean>(false);
  const [switchingDemo, setSwitchingDemo] = useState<boolean>(false);

  useEffect(() => {
    setImgLoaded(false);
    setImgError(false);
    setStreamKey((prev) => prev + 1);
  }, [sourceType]);

  const streamUrl = useMemo(() => {
    const base = getApiBaseUrl();
    const overlayParam = showOverlay ? "true" : "false";
    return `${base}/api/camera/stream?overlay=${overlayParam}&k=${streamKey}`;
  }, [showOverlay, streamKey]);

  const sourceLabel = SOURCE_LABELS[sourceType] ?? sourceType.toUpperCase();

  const handleToggleOverlay = () => {
    setImgLoaded(false);
    setImgError(false);
    setShowOverlay((prev) => !prev);
  };

  const handleRetryStream = () => {
    setImgLoaded(false);
    setImgError(false);
    setStreamKey((prev) => prev + 1);
  };

  const handleEnableDemo = async () => {
    if (switchingDemo) return;
    setSwitchingDemo(true);
    try {
      const res = await apiClient.toggleDemoMode(true);
      showToast(res.message || "Demo modu aktifleştirildi", "success");
      handleRetryStream();
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Demo moduna geçilemedi",
        "error"
      );
    } finally {
      setSwitchingDemo(false);
    }
  };

  return (
    <Card className="flex flex-col">
      <CardHeader
        title="Canlı Kamera Akışı"
        subtitle="MJPEG gerçek zamanlı görüntü ve ROI katmanı"
        action={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant={showOverlay ? "primary" : "secondary"}
              onClick={handleToggleOverlay}
              aria-pressed={showOverlay}
              aria-label="ROI katmanını aç veya kapat"
            >
              ROI Overlay: {showOverlay ? "Açık" : "Kapalı"}
            </Button>
            <Button
              size="sm"
              variant="primary"
              onClick={onOpenRoi}
              aria-label="ROI kalibrasyon editörünü aç"
            >
              ROI Kalibre Et
            </Button>
          </div>
        }
      />

      <div className="relative mt-4 aspect-video w-full overflow-hidden rounded border border-[#1F2937] bg-[#0B0F14]">
        {!imgError && (
          <img
            key={streamUrl}
            src={streamUrl}
            alt="Canlı otopark kamera yayını"
            onLoad={() => {
              setImgLoaded(true);
              setImgError(false);
            }}
            onError={() => {
              setImgLoaded(false);
              setImgError(true);
            }}
            className={[
              "h-full w-full object-contain transition-opacity duration-150",
              imgLoaded ? "opacity-100" : "opacity-0",
            ].join(" ")}
          />
        )}

        {/* Loading skeleton while MJPEG stream initializes */}
        {!imgLoaded && !imgError && (
          <div className="absolute inset-0 flex flex-col justify-between p-4">
            <div className="flex items-center justify-between">
              <Skeleton className="h-6 w-28" />
              <Skeleton className="h-6 w-20" />
            </div>
            <Skeleton className="h-full w-full my-3" />
            <div className="flex justify-between">
              <Skeleton className="h-4 w-36" />
              <Skeleton className="h-4 w-24" />
            </div>
          </div>
        )}

        {/* Error / Disconnected fallback */}
        {imgError && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-4">
            <ErrorState
              title="Kamera akışına ulaşılamadı"
              message="Aktif kamera kaynağı yanıt vermiyor veya bağlantı kesildi."
              onRetry={handleRetryStream}
            />
            {!demoMode && (
              <Button
                size="sm"
                variant="secondary"
                loading={switchingDemo}
                onClick={handleEnableDemo}
              >
                Demo Moduna Geç
              </Button>
            )}
          </div>
        )}

        {/* Clean SCADA Corner Overlays */}
        <div className="pointer-events-none absolute left-2.5 top-2.5 flex items-center gap-2">
          <div className="rounded border border-[#1F2937] bg-[#0B0F14]/90 px-2 py-1">
            <Badge variant={cameraConnected ? "success" : "warning"} dot>
              {sourceLabel}
            </Badge>
          </div>
        </div>

        <div className="pointer-events-none absolute right-2.5 top-2.5 flex items-center gap-2">
          <div className="rounded border border-[#1F2937] bg-[#0B0F14]/90 px-2.5 py-1 font-mono text-xs font-medium tabular-nums text-[#38BDF8]">
            {fps.toFixed(1)} FPS
          </div>
        </div>
      </div>
    </Card>
  );
};
