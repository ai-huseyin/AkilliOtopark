import React from "react";

export interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  elevated?: boolean;
  noPadding?: boolean;
}

export const Card: React.FC<CardProps> = ({
  elevated = false,
  noPadding = false,
  className = "",
  children,
  ...props
}) => {
  return (
    <section
      className={[
        "rounded-lg border border-[#1F2937]",
        elevated ? "bg-[#161E2E]" : "bg-[#111827]",
        noPadding ? "" : "p-4 sm:p-5",
        className,
      ]
        .filter(Boolean)
        .join(" ")}
      {...props}
    >
      {children}
    </section>
  );
};

export interface CardHeaderProps extends React.HTMLAttributes<HTMLDivElement> {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}

export const CardHeader: React.FC<CardHeaderProps> = ({
  title,
  subtitle,
  action,
  className = "",
  ...props
}) => {
  return (
    <div
      className={[
        "flex flex-wrap items-start justify-between gap-3 border-b border-[#1F2937] pb-3",
        className,
      ]
        .filter(Boolean)
        .join(" ")}
      {...props}
    >
      <div className="min-w-0">
        <h2 className="text-sm font-semibold tracking-tight text-[#F3F4F6]">
          {title}
        </h2>
        {subtitle && (
          <p className="mt-0.5 text-xs text-[#9CA3AF]">{subtitle}</p>
        )}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
};
