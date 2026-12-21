import React from "react";

export const RiskBadge: React.FC<{ category?: string | null }> = ({
  category,
}) => {
  const val = (category || "UNSCORED").toUpperCase();
  const classes =
    val === "HIGH"
      ? "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30"
      : val === "MEDIUM"
      ? "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30"
      : val === "LOW"
      ? "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30"
      : "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700";

  const dotColor =
    val === "HIGH"
      ? "bg-rose-500"
      : val === "MEDIUM"
      ? "bg-amber-500"
      : val === "LOW"
      ? "bg-emerald-500"
      : "bg-slate-400";

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 text-[11px] font-semibold tracking-wide rounded-full border whitespace-nowrap ${classes}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${dotColor}`} />
      {val}
    </span>
  );
};

export const OutcomeBadge: React.FC<{ status: string }> = ({ status }) => {
  const val = status.toLowerCase();
  const classes =
    val === "delivered"
      ? "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30"
      : val === "rto"
      ? "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30"
      : val === "cancelled_pre_shipment" || val === "cancelled_by_customer"
      ? "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700"
      : "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-500/15 dark:text-blue-300 dark:border-blue-500/30";
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 text-[11px] font-medium rounded-full border whitespace-nowrap ${classes}`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
};

export function formatINR(value: number): string {
  return `₹${Number(value || 0).toLocaleString("en-IN", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  })}`;
}
