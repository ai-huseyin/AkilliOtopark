import React from "react";
import type { DashboardStateOut, NavTabId } from "../../types/telemetry";
import { NAV_ITEMS } from "./navItems";

export interface SidebarNavProps {
  activeTab: NavTabId;
  onSelectTab: (tab: NavTabId) => void;
  unreadCount?: number;
  telemetry: DashboardStateOut | null;
}

export const SidebarNav: React.FC<SidebarNavProps> = ({
  activeTab,
  onSelectTab,
  unreadCount = 0,
  telemetry,
}) => {
  return (
    <aside
      aria-label="Ana menü"
      className="hidden w-56 shrink-0 flex-col justify-between border-r border-[#1F2937] bg-[#111827] md:flex lg:w-60"
    >
      <nav className="space-y-1 p-3">
        <p className="px-2.5 pb-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[#9CA3AF]">
          Kontrol Modülleri
        </p>
        {NAV_ITEMS.map((item) => {
          const isActive = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectTab(item.id)}
              aria-current={isActive ? "page" : undefined}
              className={[
                "flex min-h-[44px] w-full items-center justify-between rounded border px-3 py-2 text-left text-xs font-medium transition-colors",
                "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#38BDF8]",
                isActive
                  ? "border-[#38BDF8]/40 bg-[#38BDF8]/10 text-[#F3F4F6]"
                  : "border-transparent text-[#9CA3AF] hover:border-[#1F2937] hover:bg-[#161E2E] hover:text-[#F3F4F6]",
              ].join(" ")}
            >
              <span className="flex items-center gap-2.5">
                <span className={isActive ? "text-[#38BDF8]" : "text-[#9CA3AF]"}>
                  {item.renderIcon(isActive)}
                </span>
                <span>{item.label}</span>
              </span>

              <span className="flex items-center gap-1.5">
                {item.id === "notifications" && unreadCount > 0 && (
                  <span className="rounded bg-[#EF4444]/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold tabular-nums text-[#EF4444]">
                    {unreadCount}
                  </span>
                )}
                <kbd className="hidden rounded border border-[#1F2937] bg-[#0B0F14] px-1.5 py-0.5 font-mono text-[10px] text-[#9CA3AF] lg:inline-block">
                  {item.shortcut}
                </kbd>
              </span>
            </button>
          );
        })}
      </nav>

      {/* Bottom SCADA Hardware Status Summary */}
      <div className="border-t border-[#1F2937] p-3">
        <div className="rounded border border-[#1F2937] bg-[#0B0F14] p-3">
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-[#9CA3AF]">Bariyer</span>
            <span className="font-mono font-semibold tabular-nums text-[#F3F4F6]">
              {telemetry?.barrier_state ?? "—"}
            </span>
          </div>
          <div className="mt-1.5 flex items-center justify-between text-[11px]">
            <span className="text-[#9CA3AF]">Mesafe</span>
            <span className="font-mono tabular-nums text-[#38BDF8]">
              {telemetry?.ultrasonic_cm != null
                ? `${telemetry.ultrasonic_cm.toFixed(1)} cm`
                : "—"}
            </span>
          </div>
          <div className="mt-1.5 flex items-center justify-between text-[11px]">
            <span className="text-[#9CA3AF]">Doluluk</span>
            <span className="font-mono tabular-nums text-[#10B981]">
              {telemetry
                ? `%${telemetry.occupancy_rate.toFixed(0)}`
                : "—"}
            </span>
          </div>
        </div>
      </div>
    </aside>
  );
};
