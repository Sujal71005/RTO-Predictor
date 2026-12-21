import React from "react";

export const Skeleton: React.FC<{ className?: string }> = ({
  className = "",
}) => (
  <div
    className={`animate-pulse rounded-lg bg-slate-200/80 dark:bg-slate-800/80 ${className}`}
  />
);

export const KpiCardSkeleton: React.FC = () => (
  <div className="ui-card p-5 space-y-3">
    <div className="flex items-center justify-between">
      <Skeleton className="h-3.5 w-24" />
      <Skeleton className="h-9 w-9 rounded-lg" />
    </div>
    <Skeleton className="h-8 w-28" />
    <Skeleton className="h-3 w-36" />
  </div>
);

export const ChartSkeleton: React.FC<{ height?: string }> = ({
  height = "h-64",
}) => (
  <div className="ui-card p-5 space-y-4">
    <div className="flex items-center justify-between">
      <Skeleton className="h-4 w-48" />
      <Skeleton className="h-4 w-16" />
    </div>
    <Skeleton className={`w-full ${height} rounded-xl`} />
  </div>
);

export const TableSkeleton: React.FC<{ rows?: number; cols?: number }> = ({
  rows = 6,
  cols = 6,
}) => (
  <div className="ui-card overflow-hidden">
    <div className="p-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
      <Skeleton className="h-4 w-40" />
      <Skeleton className="h-4 w-20" />
    </div>
    <div className="divide-y divide-slate-100 dark:divide-slate-800/70">
      {Array.from({ length: rows }).map((_, r) => (
        <div key={r} className="flex items-center gap-4 px-4 py-3.5">
          {Array.from({ length: cols }).map((__, c) => (
            <Skeleton
              key={c}
              className={`h-3.5 ${c === 0 ? "w-28" : "flex-1"}`}
            />
          ))}
        </div>
      ))}
    </div>
  </div>
);
