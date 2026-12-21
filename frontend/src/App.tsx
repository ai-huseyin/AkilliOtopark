import { useState } from "react";
import { RoiCalibrationModal } from "./components/roi/RoiCalibrationModal";

export default function App() {
  const [roiModalOpen, setRoiModalOpen] = useState(false);

  return (
    <main className="min-h-screen bg-[#0B0F14] text-[#F3F4F6] flex items-center justify-center p-6">
      <section className="w-full max-w-md rounded-lg border border-[#1F2937] bg-[#111827] p-6">
        <div className="flex items-center justify-between border-b border-[#1F2937] pb-4">
          <h1 className="text-lg font-semibold tracking-tight">AI-PARK</h1>
          <span className="inline-flex items-center gap-2 rounded border border-[#1F2937] bg-[#161E2E] px-2.5 py-1 text-xs font-medium text-[#10B981]">
            <span className="h-2 w-2 rounded-full bg-[#10B981]" />
            Faz 05 Hazır
          </span>
        </div>
        <p className="mt-4 text-sm text-[#9CA3AF]">
          ROI kalibrasyon editörü ve canlı kamera görüntüsü üzerinden 4 park alanı (
          <span className="font-mono tabular-nums text-[#F3F4F6]">P1..P4</span>)
          kalibre edilebilir.
        </p>
        <div className="mt-5">
          <button
            type="button"
            onClick={() => setRoiModalOpen(true)}
            className="min-h-[44px] w-full rounded border border-[#38BDF8]/40 bg-[#38BDF8]/15 px-4 py-2 text-xs font-semibold text-[#38BDF8] transition hover:bg-[#38BDF8]/25 focus-visible:outline-2 focus-visible:outline-[#38BDF8]"
          >
            ROI Kalibrasyonunu Aç
          </button>
        </div>
      </section>

      <RoiCalibrationModal
        isOpen={roiModalOpen}
        onClose={() => setRoiModalOpen(false)}
      />
    </main>
  );
}
