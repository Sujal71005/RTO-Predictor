import React, { createContext, useCallback, useContext, useState } from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";

type ToastVariant = "success" | "error" | "info";

interface ToastItem {
  id: number;
  variant: ToastVariant;
  message: string;
}

interface ToastContextValue {
  showToast: (message: string, variant?: ToastVariant) => void;
  success: (message: string) => void;
  error: (message: string) => void;
  info: (message: string) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback(
    (message: string, variant: ToastVariant = "info") => {
      const id = Date.now() + Math.floor(Math.random() * 1000);
      setToasts((prev) => [...prev.slice(-4), { id, variant, message }]);
      window.setTimeout(() => {
        dismiss(id);
      }, 4500);
    },
    [dismiss]
  );

  const value: ToastContextValue = {
    showToast,
    success: (m) => showToast(m, "success"),
    error: (m) => showToast(m, "error"),
    info: (m) => showToast(m, "info"),
  };

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        className="fixed bottom-4 right-4 z-[60] flex flex-col gap-2 max-w-sm w-full pointer-events-none px-4 sm:px-0"
      >
        {toasts.map((t) => {
          const style =
            t.variant === "success"
              ? "bg-white dark:bg-slate-900 border-emerald-200 dark:border-emerald-500/40 text-slate-800 dark:text-slate-100"
              : t.variant === "error"
              ? "bg-white dark:bg-slate-900 border-rose-200 dark:border-rose-500/40 text-slate-800 dark:text-slate-100"
              : "bg-white dark:bg-slate-900 border-indigo-200 dark:border-indigo-500/40 text-slate-800 dark:text-slate-100";

          const Icon =
            t.variant === "success"
              ? CheckCircle2
              : t.variant === "error"
              ? AlertCircle
              : Info;
          const iconColor =
            t.variant === "success"
              ? "text-emerald-500"
              : t.variant === "error"
              ? "text-rose-500"
              : "text-indigo-500";

          return (
            <div
              key={t.id}
              className={`pointer-events-auto animate-toast-in flex items-start gap-2.5 px-3.5 py-3 rounded-xl border shadow-lg text-xs font-medium leading-relaxed ${style}`}
            >
              <Icon className={`w-4 h-4 shrink-0 mt-0.5 ${iconColor}`} />
              <span className="flex-1 break-words">{t.message}</span>
              <button
                type="button"
                onClick={() => dismiss(t.id)}
                aria-label="Dismiss notification"
                className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 shrink-0"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
};

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast must be used inside ToastProvider");
  }
  return ctx;
}
