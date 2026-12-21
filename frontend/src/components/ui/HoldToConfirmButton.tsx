import React, { useCallback, useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";

interface HoldToConfirmButtonProps {
  onConfirm: () => void | Promise<void>;
  label: string;
  holdingLabel?: string;
  hint?: string;
  holdDurationMs?: number;
  variant?: "danger" | "warning";
  disabled?: boolean;
  loading?: boolean;
  icon?: React.ReactNode;
  className?: string;
}

/**
 * Press-and-hold destructive action button with linear sweep progress fill.
 * Supports mouse, touch, and keyboard (Space / Enter) hold.
 */
export const HoldToConfirmButton: React.FC<HoldToConfirmButtonProps> = ({
  onConfirm,
  label,
  holdingLabel = "Keep holding...",
  hint,
  holdDurationMs = 1200,
  variant = "danger",
  disabled = false,
  loading = false,
  icon,
  className = "",
}) => {
  const [holding, setHolding] = useState(false);
  const [progress, setProgress] = useState(0);
  const rafRef = useRef<number | null>(null);
  const startTimeRef = useRef<number | null>(null);
  const confirmedRef = useRef(false);
  const keyDownRef = useRef(false);

  const stopHold = useCallback((reset = true) => {
    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    startTimeRef.current = null;
    keyDownRef.current = false;
    setHolding(false);
    if (reset) {
      setProgress(0);
    }
  }, []);

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
      }
    };
  }, []);

  const tick = useCallback(
    (now: number) => {
      if (startTimeRef.current === null) {
        startTimeRef.current = now;
      }
      const elapsed = now - startTimeRef.current;
      const pct = Math.min(100, (elapsed / holdDurationMs) * 100);
      setProgress(pct);

      if (pct >= 100) {
        if (!confirmedRef.current) {
          confirmedRef.current = true;
          stopHold(false);
          Promise.resolve(onConfirm()).finally(() => {
            confirmedRef.current = false;
            setProgress(0);
          });
        }
        return;
      }
      rafRef.current = window.requestAnimationFrame(tick);
    },
    [holdDurationMs, onConfirm, stopHold]
  );

  const startHold = useCallback(() => {
    if (disabled || loading || holding || confirmedRef.current) return;
    setHolding(true);
    setProgress(0);
    startTimeRef.current = null;
    rafRef.current = window.requestAnimationFrame(tick);
  }, [disabled, loading, holding, tick]);

  const handleKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>) => {
    if (disabled || loading) return;
    if ((e.key === " " || e.key === "Enter") && !e.repeat && !keyDownRef.current) {
      e.preventDefault();
      keyDownRef.current = true;
      startHold();
    }
  };

  const handleKeyUp = (e: React.KeyboardEvent<HTMLButtonElement>) => {
    if (e.key === " " || e.key === "Enter") {
      e.preventDefault();
      stopHold(true);
    }
  };

  const baseStyles =
    variant === "warning"
      ? "bg-amber-50 dark:bg-amber-500/15 border-amber-300 dark:border-amber-500/40 text-amber-800 dark:text-amber-200 hover:bg-amber-100/80 dark:hover:bg-amber-500/20"
      : "bg-rose-50 dark:bg-rose-500/15 border-rose-300 dark:border-rose-500/40 text-rose-700 dark:text-rose-200 hover:bg-rose-100/80 dark:hover:bg-rose-500/20";

  const fillColor =
    variant === "warning"
      ? "bg-amber-500 dark:bg-amber-500"
      : "bg-rose-600 dark:bg-rose-600";

  const activeText = progress > 45;
  const secondsLabel = (holdDurationMs / 1000).toFixed(1).replace(/\.0$/, "");
  const helperText = hint ?? `Hold ${secondsLabel}s to confirm`;

  return (
    <div className="inline-flex flex-col items-stretch sm:items-end gap-1">
      <button
        type="button"
        disabled={disabled || loading}
        aria-label={`${label}. ${helperText}`}
        onPointerDown={(e) => {
          if (e.button !== 0 && e.pointerType === "mouse") return;
          startHold();
        }}
        onPointerUp={() => stopHold(true)}
        onPointerLeave={() => stopHold(true)}
        onPointerCancel={() => stopHold(true)}
        onKeyDown={handleKeyDown}
        onKeyUp={handleKeyUp}
        onBlur={() => stopHold(true)}
        style={{
          transform: holding ? "scale(0.97)" : "scale(1)",
          transition: "transform 120ms cubic-bezier(0.22, 1, 0.36, 1)",
        }}
        className={`relative overflow-hidden select-none touch-none inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg border text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-rose-500/40 disabled:opacity-50 disabled:cursor-not-allowed ${baseStyles} ${className}`}
      >
        {/* Animated sweep fill bar */}
        <span
          aria-hidden="true"
          className={`absolute inset-y-0 left-0 pointer-events-none ${fillColor}`}
          style={{
            width: `${progress}%`,
            transition: holding ? "none" : "width 240ms cubic-bezier(0.22, 1, 0.36, 1)",
          }}
        />
        <span
          className={`relative z-10 inline-flex items-center gap-1.5 transition-colors duration-100 ${
            activeText ? "text-white" : ""
          }`}
        >
          {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : icon}
          <span>{loading ? "Processing..." : holding ? holdingLabel : label}</span>
        </span>
      </button>
      {!loading && (
        <span className="text-[10px] text-slate-500 dark:text-slate-400 text-center sm:text-right leading-none">
          {holding ? `${Math.round(progress)}%` : helperText}
        </span>
      )}
    </div>
  );
};
