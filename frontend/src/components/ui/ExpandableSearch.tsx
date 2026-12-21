import React, { useEffect, useRef, useState } from "react";
import { Search, X } from "lucide-react";

interface ExpandableSearchProps {
  value: string;
  onChange: (value: string) => void;
  onSubmit?: () => void;
  placeholder?: string;
  ariaLabel?: string;
  className?: string;
}

/**
 * Animated expandable search icon button -> full search input.
 * Auto-focuses on expand, clears with X button, and collapses on Escape/blur when empty.
 */
export const ExpandableSearch: React.FC<ExpandableSearchProps> = ({
  value,
  onChange,
  onSubmit,
  placeholder = "Search...",
  ariaLabel = "Search",
  className = "",
}) => {
  const [expanded, setExpanded] = useState<boolean>(Boolean(value));
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (value && !expanded) {
      setExpanded(true);
    }
  }, [value, expanded]);

  const handleOpen = () => {
    setExpanded(true);
    window.setTimeout(() => {
      inputRef.current?.focus();
    }, 30);
  };

  const handleClear = () => {
    onChange("");
    inputRef.current?.focus();
  };

  const handleBlur = () => {
    if (!value.trim()) {
      setExpanded(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Escape") {
      e.preventDefault();
      if (value) {
        onChange("");
      } else {
        setExpanded(false);
        inputRef.current?.blur();
      }
    } else if (e.key === "Enter" && onSubmit) {
      e.preventDefault();
      onSubmit();
    }
  };

  return (
    <div
      className={`relative flex items-center h-10 rounded-xl border transition-all duration-300 ease-out overflow-hidden ${
        expanded
          ? "w-full sm:w-64 bg-white dark:bg-slate-900 border-indigo-400/70 dark:border-indigo-500/60 ring-2 ring-indigo-500/15 shadow-sm"
          : "w-10 bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer"
      } ${className}`}
    >
      <button
        type="button"
        onClick={handleOpen}
        aria-label={ariaLabel}
        title={expanded ? undefined : placeholder}
        className="flex items-center justify-center w-10 h-10 shrink-0 text-slate-500 dark:text-slate-400 hover:text-indigo-600 dark:hover:text-indigo-400 transition-colors"
      >
        <Search className="w-4 h-4" />
      </button>

      <input
        ref={inputRef}
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onBlur={handleBlur}
        onKeyDown={handleKeyDown}
        placeholder={placeholder}
        aria-label={placeholder}
        tabIndex={expanded ? 0 : -1}
        className={`h-full bg-transparent text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none transition-opacity duration-200 ${
          expanded ? "flex-1 min-w-0 pr-8 opacity-100" : "w-0 opacity-0 pointer-events-none"
        }`}
      />

      {expanded && value && (
        <button
          type="button"
          onMouseDown={(e) => e.preventDefault()}
          onClick={handleClear}
          aria-label="Clear search"
          className="absolute right-2 p-1 rounded-full text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      )}
    </div>
  );
};
