import React from "react";

export interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {
  lines?: number;
}

export const Skeleton: React.FC<SkeletonProps> = ({
  className = "h-4 w-full",
  ...props
}) => {
  return (
    <div
      aria-hidden="true"
      className={[
        "animate-pulse rounded bg-[#1F2937]/80",
        className,
      ]
        .filter(Boolean)
        .join(" ")}
      {...props}
    />
  );
};

export const SkeletonCard: React.FC<{ lines?: number }> = ({ lines = 3 }) => {
  return (
    <div
      aria-busy="true"
      aria-label="Yükleniyor"
      className="rounded-lg border border-[#1F2937] bg-[#111827] p-4 sm:p-5"
    >
      <div className="flex items-center justify-between border-b border-[#1F2937] pb-3">
        <Skeleton className="h-4 w-32" />
        <Skeleton className="h-5 w-16" />
      </div>
      <div className="mt-4 space-y-2.5">
        {Array.from({ length: lines }).map((_, idx) => (
          <Skeleton
            key={idx}
            className={idx === lines - 1 ? "h-3.5 w-2/3" : "h-3.5 w-full"}
          />
        ))}
      </div>
    </div>
  );
};
