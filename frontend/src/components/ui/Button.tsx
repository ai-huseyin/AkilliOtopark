import React from "react";

export type ButtonVariant = "primary" | "secondary" | "success" | "danger" | "ghost";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  fullWidth?: boolean;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "border-[#38BDF8]/40 bg-[#38BDF8]/15 text-[#38BDF8] hover:bg-[#38BDF8]/25",
  secondary:
    "border-[#1F2937] bg-[#161E2E] text-[#F3F4F6] hover:border-[#374151] hover:bg-[#1F2937]",
  success:
    "border-[#10B981]/40 bg-[#10B981]/15 text-[#10B981] hover:bg-[#10B981]/25",
  danger:
    "border-[#EF4444]/40 bg-[#EF4444]/15 text-[#EF4444] hover:bg-[#EF4444]/25",
  ghost:
    "border-transparent bg-transparent text-[#9CA3AF] hover:bg-[#161E2E] hover:text-[#F3F4F6]",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "min-h-[36px] px-2.5 py-1.5 text-xs",
  md: "min-h-[44px] px-3.5 py-2 text-xs sm:text-sm",
  lg: "min-h-[48px] px-5 py-2.5 text-sm",
};

export const Button: React.FC<ButtonProps> = ({
  variant = "secondary",
  size = "md",
  loading = false,
  fullWidth = false,
  disabled,
  className = "",
  type = "button",
  children,
  ...props
}) => {
  const isDisabled = disabled || loading;

  return (
    <button
      type={type}
      disabled={isDisabled}
      className={[
        "inline-flex items-center justify-center gap-2 rounded border font-medium transition-colors",
        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#38BDF8]",
        "disabled:cursor-not-allowed disabled:opacity-50",
        VARIANT_CLASSES[variant],
        SIZE_CLASSES[size],
        fullWidth ? "w-full" : "",
        className,
      ]
        .filter(Boolean)
        .join(" ")}
      {...props}
    >
      {loading && (
        <span
          aria-hidden="true"
          className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"
        />
      )}
      {children}
    </button>
  );
};
