import React, { useEffect, useLayoutEffect, useRef, useState } from "react";

export interface OriginMenuItem {
  id: string;
  label: string;
  icon?: React.ReactNode;
  description?: string;
  danger?: boolean;
  disabled?: boolean;
  dividerBefore?: boolean;
  onSelect: () => void;
}

interface OriginAwareMenuProps {
  trigger: (props: {
    open: boolean;
    onClick: (e: React.MouseEvent<HTMLButtonElement>) => void;
    "aria-expanded": boolean;
    "aria-haspopup": "menu";
  }) => React.ReactNode;
  items: OriginMenuItem[];
  header?: React.ReactNode;
  align?: "left" | "right";
  widthClass?: string;
  className?: string;
}

/**
 * Contextual menu popover that dynamically computes its CSS transform-origin
 * based on alignment and available viewport space (flips upward near bottom edge).
 */
export const OriginAwareMenu: React.FC<OriginAwareMenuProps> = ({
  trigger,
  items,
  header,
  align = "right",
  widthClass = "w-56",
  className = "",
}) => {
  const [rendered, setRendered] = useState(false);
  const [open, setOpen] = useState(false);
  const [placeAbove, setPlaceAbove] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);
  const closeTimerRef = useRef<number | null>(null);
  const itemRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const closeMenu = () => {
    setOpen(false);
    if (closeTimerRef.current) window.clearTimeout(closeTimerRef.current);
    closeTimerRef.current = window.setTimeout(() => {
      setRendered(false);
    }, 130);
  };

  const openMenu = () => {
    if (closeTimerRef.current) window.clearTimeout(closeTimerRef.current);
    setRendered(true);
    window.requestAnimationFrame(() => {
      setOpen(true);
    });
  };

  const toggleMenu = (e: React.MouseEvent<HTMLButtonElement>) => {
    e.stopPropagation();
    if (open) {
      closeMenu();
    } else {
      openMenu();
    }
  };

  useLayoutEffect(() => {
    if (!rendered || !rootRef.current) return;
    const rect = rootRef.current.getBoundingClientRect();
    const estimatedHeight = header ? 240 : items.length * 42 + 24;
    const spaceBelow = window.innerHeight - rect.bottom;
    const spaceAbove = rect.top;
    setPlaceAbove(spaceBelow < estimatedHeight && spaceAbove > spaceBelow);
  }, [rendered, items.length, header]);

  useEffect(() => {
    if (!rendered) return;
    const onPointerDown = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        closeMenu();
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        closeMenu();
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [rendered]);

  useEffect(() => {
    return () => {
      if (closeTimerRef.current) window.clearTimeout(closeTimerRef.current);
    };
  }, []);

  const handleMenuKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    const enabledIndices = items
      .map((item, idx) => (!item.disabled ? idx : -1))
      .filter((idx) => idx >= 0);
    if (enabledIndices.length === 0) return;

    const currentIdx = itemRefs.current.findIndex((el) => el === document.activeElement);
    const pos = enabledIndices.indexOf(currentIdx);

    if (e.key === "ArrowDown") {
      e.preventDefault();
      const next = enabledIndices[(pos + 1) % enabledIndices.length];
      itemRefs.current[next]?.focus();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      const prev =
        enabledIndices[(pos - 1 + enabledIndices.length) % enabledIndices.length];
      itemRefs.current[prev]?.focus();
    } else if (e.key === "Home") {
      e.preventDefault();
      itemRefs.current[enabledIndices[0]]?.focus();
    } else if (e.key === "End") {
      e.preventDefault();
      itemRefs.current[enabledIndices[enabledIndices.length - 1]]?.focus();
    }
  };

  const verticalOrigin = placeAbove ? "bottom" : "top";
  const horizontalOrigin = align === "right" ? "right" : "left";
  const origin = `${verticalOrigin} ${horizontalOrigin}`;
  const posClass = `${placeAbove ? "bottom-full mb-2" : "top-full mt-2"} ${
    align === "right" ? "right-0" : "left-0"
  }`;

  return (
    <div ref={rootRef} className={`relative inline-flex ${className}`}>
      {trigger({
        open,
        onClick: toggleMenu,
        "aria-expanded": open,
        "aria-haspopup": "menu",
      })}

      {rendered && (
        <div
          ref={menuRef}
          role="menu"
          onKeyDown={handleMenuKeyDown}
          onClick={(e) => e.stopPropagation()}
          style={{
            transformOrigin: origin,
            transform: open ? "scale(1)" : "scale(0.92)",
            opacity: open ? 1 : 0,
            transition: open
              ? "transform 180ms cubic-bezier(0.16, 1, 0.3, 1), opacity 160ms ease-out"
              : "transform 120ms ease-in, opacity 120ms ease-in",
          }}
          className={`absolute z-50 ${posClass} ${widthClass} rounded-xl bg-white dark:bg-[#0f172a] border border-slate-200 dark:border-slate-700/80 shadow-xl shadow-slate-900/10 dark:shadow-black/50 p-1.5`}
        >
          {header && (
            <div className="px-2.5 py-2 mb-1 border-b border-slate-100 dark:border-slate-800">
              {header}
            </div>
          )}
          <div className="space-y-0.5">
            {items.map((item, idx) => (
              <React.Fragment key={item.id}>
                {item.dividerBefore && (
                  <div className="my-1 border-t border-slate-100 dark:border-slate-800" />
                )}
                <button
                  type="button"
                  role="menuitem"
                  disabled={item.disabled}
                  ref={(el) => {
                    itemRefs.current[idx] = el;
                  }}
                  onClick={() => {
                    if (item.disabled) return;
                    closeMenu();
                    item.onSelect();
                  }}
                  className={`w-full flex items-start gap-2.5 px-2.5 py-2 rounded-lg text-left text-xs font-medium transition-colors focus:outline-none disabled:opacity-45 disabled:cursor-not-allowed ${
                    item.danger
                      ? "text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-500/10 focus:bg-rose-50 dark:focus:bg-rose-500/10"
                      : "text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 focus:bg-slate-100 dark:focus:bg-slate-800"
                  }`}
                >
                  {item.icon && (
                    <span className="shrink-0 mt-0.5">{item.icon}</span>
                  )}
                  <span className="min-w-0 flex-1">
                    <span className="block truncate">{item.label}</span>
                    {item.description && (
                      <span className="block text-[11px] font-normal text-slate-500 dark:text-slate-400 truncate mt-0.5">
                        {item.description}
                      </span>
                    )}
                  </span>
                </button>
              </React.Fragment>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
