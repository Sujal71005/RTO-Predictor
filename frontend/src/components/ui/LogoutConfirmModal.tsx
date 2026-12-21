import React, { useEffect } from "react";
import { LogOut, X } from "lucide-react";
import { HoldToConfirmButton } from "./HoldToConfirmButton";

interface LogoutConfirmModalProps {
  open: boolean;
  sellerName?: string;
  sellerEmail?: string;
  onCancel: () => void;
  onConfirm: () => void;
}

export const LogoutConfirmModal: React.FC<LogoutConfirmModalProps> = ({
  open,
  sellerName,
  sellerEmail,
  onCancel,
  onConfirm,
}) => {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCancel();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onCancel]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="logout-modal-title"
    >
      <div
        className="fixed inset-0 bg-slate-950/60 backdrop-blur-[2px] animate-backdrop-in"
        onClick={onCancel}
      />
      <div className="relative z-10 w-full max-w-sm rounded-2xl bg-white dark:bg-[#111827] border border-slate-200 dark:border-slate-800 shadow-2xl p-6 space-y-5 animate-modal-in">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-xl bg-rose-50 dark:bg-rose-500/15 text-rose-600 dark:text-rose-400 flex items-center justify-center shrink-0">
              <LogOut className="w-5 h-5" />
            </div>
            <div>
              <h2
                id="logout-modal-title"
                className="text-base font-bold text-slate-900 dark:text-white"
              >
                Sign out of your account?
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 leading-relaxed">
                {sellerName || sellerEmail ? (
                  <>
                    Signed in as{" "}
                    <span className="font-semibold text-slate-700 dark:text-slate-200">
                      {sellerEmail || sellerName}
                    </span>
                    . Your active session will be cleared on this browser tab.
                  </>
                ) : (
                  "Your active session will be cleared on this browser tab."
                )}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onCancel}
            aria-label="Close modal"
            className="p-1 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex items-start justify-end gap-2.5 pt-1">
          <button
            type="button"
            onClick={onCancel}
            className="px-4 py-2 text-xs font-medium rounded-lg border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
          >
            Cancel
          </button>
          <HoldToConfirmButton
            label="Hold to Sign Out"
            holdingLabel="Signing out..."
            variant="danger"
            holdDurationMs={1200}
            icon={<LogOut className="w-3.5 h-3.5" />}
            onConfirm={onConfirm}
          />
        </div>
      </div>
    </div>
  );
};
