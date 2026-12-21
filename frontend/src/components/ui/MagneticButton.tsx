import React, { useEffect, useRef, useState } from "react";

interface MagneticButtonProps {
  children: React.ReactNode;
  maxOffset?: number;
  className?: string;
  fullWidth?: boolean;
  disabled?: boolean;
}

/**
 * Subtle cursor-following wrapper for primary CTAs.
 * Automatically disabled on touch devices and when prefers-reduced-motion is active.
 */
export const MagneticButton: React.FC<MagneticButtonProps> = ({
  children,
  maxOffset = 6,
  className = "",
  fullWidth = false,
  disabled = false,
}) => {
  const ref = useRef<HTMLDivElement | null>(null);
  const [offset, setOffset] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [active, setActive] = useState(false);
  const [enabled, setEnabled] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const coarse = window.matchMedia("(pointer: coarse)").matches;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    setEnabled(!coarse && !reduced);
  }, []);

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!enabled || disabled || !ref.current || e.pointerType === "touch") return;
    const rect = ref.current.getBoundingClientRect();
    const relX = (e.clientX - (rect.left + rect.width / 2)) / (rect.width / 2 || 1);
    const relY = (e.clientY - (rect.top + rect.height / 2)) / (rect.height / 2 || 1);
    const clamp = (v: number) => Math.max(-1, Math.min(1, v));
    setActive(true);
    setOffset({
      x: clamp(relX) * maxOffset,
      y: clamp(relY) * maxOffset,
    });
  };

  const handlePointerLeave = () => {
    setActive(false);
    setOffset({ x: 0, y: 0 });
  };

  return (
    <div
      ref={ref}
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      className={`${fullWidth ? "flex w-full" : "inline-flex"} ${className}`}
      style={{
        transform: `translate3d(${offset.x.toFixed(2)}px, ${offset.y.toFixed(2)}px, 0)`,
        transition: active
          ? "transform 90ms cubic-bezier(0.22, 1, 0.36, 1)"
          : "transform 360ms cubic-bezier(0.22, 1, 0.36, 1)",
        willChange: active ? "transform" : "auto",
      }}
    >
      {children}
    </div>
  );
};
