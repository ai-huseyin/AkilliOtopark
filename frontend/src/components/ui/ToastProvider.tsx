import React, { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";

export type ToastType = "success" | "error" | "warning" | "info";

export interface ToastItem {
  id: number;
  type: ToastType;
  title?: string;
  message: string;
}

interface ToastContextValue {
  showToast: (message: string, type?: ToastType, title?: string) => void;
  dismissToast: (id: number) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

const TYPE_STYLES: Record<ToastType, string> = {
  success: "border-[#10B981]/45 bg-[#111827] text-[#10B981]",
  error: "border-[#EF4444]/45 bg-[#111827] text-[#EF4444]",
  warning: "border-[#F59E0B]/45 bg-[#111827] text-[#F59E0B]",
  info: "border-[#38BDF8]/45 bg-[#111827] text-[#38BDF8]",
};

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const nextIdRef = useRef(1);

  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const showToast = useCallback(
    (message: string, type: ToastType = "info", title?: string) => {
      const id = nextIdRef.current++;
      setToasts((prev) => [...prev.slice(-3), { id, type, title, message }]);
      window.setTimeout(() => {
        setToasts((prev) => prev.filter((item) => item.id !== id));
      }, 4000);
    },
    []
  );

  const value = useMemo(
    () => ({ showToast, dismissToast }),
    [showToast, dismissToast]
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        aria-label="Bildirimler"
        className="pointer-events-none fixed right-4 bottom-20 z-50 flex w-full max-w-xs flex-col gap-2 md:bottom-4"
      >
        {toasts.map((toast) => (
          <div
            key={toast.id}
            role="status"
            className={[
              "pointer-events-auto flex items-start justify-between gap-3 rounded-lg border px-3.5 py-2.5 text-xs shadow-lg",
              TYPE_STYLES[toast.type],
            ].join(" ")}
          >
            <div className="min-w-0">
              {toast.title && (
                <p className="font-semibold text-[#F3F4F6]">{toast.title}</p>
              )}
              <p className="text-[#F3F4F6]/90">{toast.message}</p>
            </div>
            <button
              type="button"
              aria-label="Bildirimi kapat"
              onClick={() => dismissToast(toast.id)}
              className="shrink-0 rounded p-1 text-[#9CA3AF] hover:bg-[#1F2937] hover:text-[#F3F4F6] focus-visible:outline-2 focus-visible:outline-[#38BDF8]"
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                aria-hidden="true"
              >
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
};

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast must be used within a ToastProvider");
  }
  return ctx;
}
