import React from "react";

export type BadgeVariant = "neutral" | "success" | "danger" | "warning" | "info";

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
  dot?: boolean;
  pulse?: boolean;
}

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  neutral: "border-[#1F2937] bg-[#161E2E] text-[#9CA3AF]",
  success: "border-[#10B981]/35 bg-[#10B981]/10 text-[#10B981]",
  danger: "border-[#EF4444]/35 bg-[#EF4444]/10 text-[#EF4444]",
  warning: "border-[#F59E0B]/35 bg-[#F59E0B]/10 text-[#F59E0B]",
  info: "border-[#38BDF8]/35 bg-[#38BDF8]/10 text-[#38BDF8]",
};

const DOT_CLASSES: Record<BadgeVariant, string> = {
  neutral: "bg-[#9CA3AF]",
  success: "bg-[#10B981]",
  danger: "bg-[#EF4444]",
  warning: "bg-[#F59E0B]",
  info: "bg-[#38BDF8]",
};

export const Badge: React.FC<BadgeProps> = ({
  variant = "neutral",
  dot = false,
  pulse = false,
  className = "",
  children,
  ...props
}) => {
  return (
    <span
      className={[
        "inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-xs font-medium tabular-nums",
        VARIANT_CLASSES[variant],
        className,
      ]
        .filter(Boolean)
        .join(" ")}
      {...props}
    >
      {dot && (
        <span
          aria-hidden="true"
          className={[
            "h-1.5 w-1.5 rounded-full",
            DOT_CLASSES[variant],
            pulse ? "animate-pulse" : "",
          ]
            .filter(Boolean)
            .join(" ")}
        />
      )}
      {children}
    </span>
  );
};
