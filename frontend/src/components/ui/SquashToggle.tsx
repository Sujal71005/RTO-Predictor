import React, { useEffect, useRef, useState } from "react";

interface SquashToggleProps {
  checked: boolean;
  onChange: () => void;
  disabled?: boolean;
  size?: "sm" | "md";
  ariaLabel: string;
  className?: string;
}

/**
 * Elastic squash-and-stretch toggle switch.
 * Stretches horizontally while sliding, then springs back to a circle.
 */
export const SquashToggle: React.FC<SquashToggleProps> = ({
  checked,
  onChange,
  disabled = false,
  size = "md",
  ariaLabel,
  className = "",
}) => {
  const [stretching, setStretching] = useState(false);
  const firstRender = useRef(true);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false;
      return;
    }
    const reduced =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (reduced) return;

    setStretching(true);
    if (timerRef.current) window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => {
      setStretching(false);
    }, 180);

    return () => {
      if (timerRef.current) window.clearTimeout(timerRef.current);
    };
  }, [checked]);

  const handleKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>) => {
    if (disabled) return;
    if (e.key === " " || e.key === "Enter") {
      e.preventDefault();
      onChange();
    }
  };

  const trackDims = size === "sm" ? "h-6 w-11" : "h-7 w-[52px]";
  const thumbDims = size === "sm" ? "h-4 w-4" : "h-5 w-5";
  const translateX =
    size === "sm"
      ? checked
        ? "translateX(20px)"
        : "translateX(2px)"
      : checked
      ? "translateX(24px)"
      : "translateX(2px)";

  const scaleTransform = stretching ? "scaleX(1.32) scaleY(0.82)" : "scaleX(1) scaleY(1)";
  const origin = checked ? "right center" : "left center";

  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={ariaLabel}
      disabled={disabled}
      onClick={onChange}
      onKeyDown={handleKeyDown}
      className={`relative inline-flex shrink-0 cursor-pointer items-center rounded-full border-2 border-transparent transition-colors duration-300 ease-out focus:outline-none focus:ring-2 focus:ring-indigo-500/40 focus:ring-offset-2 focus:ring-offset-white dark:focus:ring-offset-[#111827] disabled:opacity-50 disabled:cursor-not-allowed ${trackDims} ${
        checked
          ? "bg-emerald-500 dark:bg-emerald-500"
          : "bg-slate-300 dark:bg-slate-700"
      } ${className}`}
    >
      <span
        aria-hidden="true"
        className={`pointer-events-none inline-block rounded-full bg-white shadow-sm ${thumbDims}`}
        style={{
          transform: `${translateX} ${scaleTransform}`,
          transformOrigin: origin,
          transition: stretching
            ? "transform 160ms cubic-bezier(0.34, 1.56, 0.64, 1)"
            : "transform 300ms cubic-bezier(0.34, 1.56, 0.64, 1)",
        }}
      />
    </button>
  );
};
