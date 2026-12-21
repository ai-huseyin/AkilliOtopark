export default function App() {
  return (
    <main className="min-h-screen bg-[#0B0F14] text-[#F3F4F6] flex items-center justify-center p-6">
      <section className="w-full max-w-md rounded-lg border border-[#1F2937] bg-[#111827] p-6">
        <div className="flex items-center justify-between border-b border-[#1F2937] pb-4">
          <h1 className="text-lg font-semibold tracking-tight">AI-PARK</h1>
          <span className="inline-flex items-center gap-2 rounded border border-[#1F2937] bg-[#161E2E] px-2.5 py-1 text-xs font-medium text-[#10B981]">
            <span className="h-2 w-2 rounded-full bg-[#10B981]" />
            Faz 01 Hazır
          </span>
        </div>
        <p className="mt-4 text-sm text-[#9CA3AF]">
          Mimari, ortam yapılandırması ve güvenlik temeli kuruldu. Kapasite:{" "}
          <span className="font-mono tabular-nums text-[#F3F4F6]">4</span> park alanı.
        </p>
      </section>
    </main>
  );
}
