import React, { useCallback, useLayoutEffect, useRef, useState } from "react";

export interface SegmentedOption<T extends string> {
  value: T;
  label: string;
  icon?: React.ReactNode;
  count?: number;
}

interface SlidingSegmentedControlProps<T extends string> {
  options: SegmentedOption<T>[];
  value: T;
  onChange: (value: T) => void;
  fullWidth?: boolean;
  size?: "sm" | "md";
  ariaLabel?: string;
  className?: string;
}

/**
 * Segmented control with a smooth spring-gliding active pill indicator.
 */
export function SlidingSegmentedControl<T extends string>({
  options,
  value,
  onChange,
  fullWidth = false,
  size = "md",
  ariaLabel,
  className = "",
}: SlidingSegmentedControlProps<T>) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const btnRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const [pill, setPill] = useState<{ left: number; width: number; ready: boolean }>({
    left: 0,
    width: 0,
    ready: false,
  });

  const measure = useCallback(() => {
    const activeBtn = btnRefs.current[value];
    if (!activeBtn) return;
    setPill({
      left: activeBtn.offsetLeft,
      width: activeBtn.offsetWidth,
      ready: activeBtn.offsetWidth > 0,
    });
  }, [value]);

  useLayoutEffect(() => {
    measure();
    if (typeof ResizeObserver === "undefined" || !containerRef.current) return;
    const ro = new ResizeObserver(() => measure());
    ro.observe(containerRef.current);
    return () => ro.disconnect();
  }, [measure, options.length]);

  const paddingClass = size === "sm" ? "px-2.5 py-1.5 text-xs" : "px-3.5 py-2 text-sm";

  return (
    <div
      className={`overflow-x-auto max-w-full ${fullWidth ? "w-full" : "inline-flex"} ${className}`}
    >
      <div
        ref={containerRef}
        role="tablist"
        aria-label={ariaLabel}
        className={`relative p-1 rounded-xl bg-slate-100 dark:bg-slate-800/80 border border-slate-200/80 dark:border-slate-700/70 ${
          fullWidth ? "grid w-full" : "inline-flex items-center gap-0.5"
        }`}
        style={
          fullWidth
            ? { gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }
            : undefined
        }
      >
        {/* Sliding active background pill */}
        <span
          aria-hidden="true"
          className="absolute top-1 bottom-1 left-0 rounded-lg bg-white dark:bg-slate-900 shadow-sm border border-slate-200/60 dark:border-slate-700/70 pointer-events-none"
          style={{
            transform: `translateX(${pill.left}px)`,
            width: `${pill.width}px`,
            opacity: pill.ready ? 1 : 0,
            transition:
              "transform 280ms cubic-bezier(0.34, 1.25, 0.64, 1), width 280ms cubic-bezier(0.34, 1.25, 0.64, 1), opacity 150ms ease",
          }}
        />

        {options.map((opt) => {
          const isActive = opt.value === value;
          return (
            <button
              key={opt.value}
              type="button"
              role="tab"
              aria-selected={isActive}
              ref={(el) => {
                btnRefs.current[opt.value] = el;
              }}
              onClick={() => onChange(opt.value)}
              className={`relative z-10 inline-flex items-center justify-center gap-1.5 font-medium rounded-lg whitespace-nowrap transition-colors duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500/40 ${paddingClass} ${
                isActive
                  ? "text-indigo-600 dark:text-indigo-400"
                  : "text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200"
              }`}
            >
              {opt.icon && <span className="shrink-0">{opt.icon}</span>}
              <span>{opt.label}</span>
              {typeof opt.count === "number" && (
                <span
                  className={`px-1.5 py-0.5 text-[10px] font-semibold rounded-full tabular-nums ${
                    isActive
                      ? "bg-indigo-50 dark:bg-indigo-500/20 text-indigo-600 dark:text-indigo-300"
                      : "bg-slate-200/80 dark:bg-slate-700/80 text-slate-600 dark:text-slate-300"
                  }`}
                >
                  {opt.count}
                </span>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
