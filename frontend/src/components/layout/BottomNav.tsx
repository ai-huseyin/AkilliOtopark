import React from "react";
import type { NavTabId } from "../../types/telemetry";
import { NAV_ITEMS } from "./navItems";

export interface BottomNavProps {
  activeTab: NavTabId;
  onSelectTab: (tab: NavTabId) => void;
  unreadCount?: number;
}

export const BottomNav: React.FC<BottomNavProps> = ({
  activeTab,
  onSelectTab,
  unreadCount = 0,
}) => {
  return (
    <nav
      aria-label="Mobil alt navigasyon"
      className="fixed inset-x-0 bottom-0 z-30 border-t border-[#1F2937] bg-[#111827] md:hidden"
    >
      <div className="grid grid-cols-4">
        {NAV_ITEMS.map((item) => {
          const isActive = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectTab(item.id)}
              aria-current={isActive ? "page" : undefined}
              aria-label={item.label}
              className={[
                "relative flex min-h-[52px] min-w-[44px] flex-col items-center justify-center gap-1 px-1 py-1.5 text-[11px] font-medium transition-colors",
                "focus-visible:outline-2 focus-visible:outline-inset focus-visible:outline-[#38BDF8]",
                isActive ? "text-[#38BDF8]" : "text-[#9CA3AF] hover:text-[#F3F4F6]",
              ].join(" ")}
            >
              {isActive && (
                <span
                  aria-hidden="true"
                  className="absolute inset-x-4 top-0 h-0.5 bg-[#38BDF8]"
                />
              )}
              <span className="relative">
                {item.renderIcon(isActive)}
                {item.id === "notifications" && unreadCount > 0 && (
                  <span className="absolute -top-1.5 -right-2 rounded-full bg-[#EF4444] px-1 font-mono text-[9px] font-bold tabular-nums text-[#F3F4F6]">
                    {unreadCount}
                  </span>
                )}
              </span>
              <span className="truncate">{item.shortLabel}</span>
            </button>
          );
        })}
      </div>
    </nav>
  );
};
