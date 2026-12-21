import React from "react";

interface BadgeStyle {
  label: string;
  classes: string;
}

const STATUS_STYLES: Record<string, BadgeStyle> = {
  // Import statuses
  completed: {
    label: "Completed",
    classes:
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
  },
  completed_with_duplicates: {
    label: "Duplicates Skipped",
    classes:
      "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30",
  },
  failed: {
    label: "Failed",
    classes:
      "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30",
  },
  processing: {
    label: "Processing",
    classes:
      "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-500/15 dark:text-blue-300 dark:border-blue-500/30",
  },

  // Intervention execution statuses
  executed_dry_run: {
    label: "Executed (Dry-Run)",
    classes:
      "bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-500/15 dark:text-indigo-300 dark:border-indigo-500/30",
  },
  executed_live: {
    label: "Executed (Live)",
    classes:
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
  },
  pending_approval: {
    label: "Pending Approval",
    classes:
      "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30",
  },
  skipped: {
    label: "Skipped",
    classes:
      "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  },
  skip: {
    label: "Skip",
    classes:
      "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  },

  // Playbook / Intervention actions
  whatsapp_confirmation: {
    label: "WhatsApp Confirmation",
    classes:
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
  },
  prepaid_nudge: {
    label: "Prepaid Nudge",
    classes:
      "bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-500/15 dark:text-indigo-300 dark:border-indigo-500/30",
  },
  address_verification: {
    label: "Address Check",
    classes:
      "bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-500/15 dark:text-sky-300 dark:border-sky-500/30",
  },
  partial_advance: {
    label: "Token Advance",
    classes:
      "bg-purple-50 text-purple-700 border-purple-200 dark:bg-purple-500/15 dark:text-purple-300 dark:border-purple-500/30",
  },
  sms_confirmation: {
    label: "SMS Confirmation",
    classes:
      "bg-cyan-50 text-cyan-700 border-cyan-200 dark:bg-cyan-500/15 dark:text-cyan-300 dark:border-cyan-500/30",
  },
  confirmation_call: {
    label: "Confirmation Call",
    classes:
      "bg-orange-50 text-orange-700 border-orange-200 dark:bg-orange-500/15 dark:text-orange-300 dark:border-orange-500/30",
  },
  manual_review: {
    label: "Manual Review",
    classes:
      "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30",
  },
  standard_processing: {
    label: "Standard Processing",
    classes:
      "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  },
  no_action: {
    label: "No Action",
    classes:
      "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  },

  // Customer responses
  awaiting_response: {
    label: "Awaiting Reply",
    classes:
      "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30",
  },
  confirmed: {
    label: "Confirmed",
    classes:
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
  },
  converted_to_prepaid: {
    label: "Converted to Prepaid",
    classes:
      "bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-500/15 dark:text-indigo-300 dark:border-indigo-500/30",
  },
  cancelled_by_customer: {
    label: "Cancelled by Customer",
    classes:
      "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  },
  no_response: {
    label: "No Response",
    classes:
      "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:border-slate-700",
  },
  not_applicable: {
    label: "Not Applicable",
    classes:
      "bg-slate-100 text-slate-500 border-slate-200 dark:bg-slate-800/80 dark:text-slate-400 dark:border-slate-700",
  },

  // Order outcomes
  cancelled_pre_shipment: {
    label: "Cancelled Pre-Ship",
    classes:
      "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  },
  delivered: {
    label: "Delivered",
    classes:
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
  },
  rto: {
    label: "RTO",
    classes:
      "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30",
  },
  pending: {
    label: "Pending",
    classes:
      "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-500/15 dark:text-blue-300 dark:border-blue-500/30",
  },
  unresolved: {
    label: "Unresolved",
    classes:
      "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30",
  },

  // Notification delivery & provider modes
  dry_run: {
    label: "Dry-Run",
    classes:
      "bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-500/15 dark:text-indigo-300 dark:border-indigo-500/30",
  },
  live: {
    label: "Live",
    classes:
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
  },
  sent_dry_run: {
    label: "Sent (Dry-Run)",
    classes:
      "bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-500/15 dark:text-indigo-300 dark:border-indigo-500/30",
  },
  logged_dry_run: {
    label: "Logged (Dry-Run)",
    classes:
      "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  },
  sent: {
    label: "Sent",
    classes:
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
  },
  queued: {
    label: "Queued",
    classes:
      "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-500/15 dark:text-blue-300 dark:border-blue-500/30",
  },
  blocked_opt_out: {
    label: "Opted Out",
    classes:
      "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30",
  },
  whatsapp: {
    label: "WhatsApp",
    classes:
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
  },
  sms: {
    label: "SMS",
    classes:
      "bg-cyan-50 text-cyan-700 border-cyan-200 dark:bg-cyan-500/15 dark:text-cyan-300 dark:border-cyan-500/30",
  },

  // Data sources / Reliability
  seller_derived: {
    label: "Verified Sample",
    classes:
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
  },
  insufficient_data: {
    label: "Low Sample",
    classes:
      "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  },
  unseen_pincode: {
    label: "New Pincode",
    classes:
      "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  },
  neutral_fallback: {
    label: "Baseline Prior",
    classes:
      "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  },

  // Import sources / Integration statuses
  csv_upload: {
    label: "CSV Upload",
    classes:
      "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  },
  demo_seed: {
    label: "Store Data",
    classes:
      "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  },
  connected: {
    label: "Connected",
    classes:
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30",
  },
  adapter_ready: {
    label: "Adapter Ready",
    classes:
      "bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-500/15 dark:text-sky-300 dark:border-sky-500/30",
  },
  not_configured: {
    label: "Not Configured",
    classes:
      "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  },
};

export function humanizeLabel(value?: string | null): string {
  if (!value) return "—";
  const key = value.toLowerCase().trim();
  if (STATUS_STYLES[key]) {
    return STATUS_STYLES[key].label;
  }
  return value
    .replace(/_/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export const StatusBadge: React.FC<{
  status?: string | null;
  label?: string;
  className?: string;
}> = ({ status, label, className = "" }) => {
  const key = (status || "").toLowerCase().trim();
  const entry = STATUS_STYLES[key];
  const classes =
    entry?.classes ||
    "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700";
  const text = label || entry?.label || humanizeLabel(status);

  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 text-[11px] font-medium rounded-full border whitespace-nowrap ${classes} ${className}`}
    >
      {text}
    </span>
  );
};

export const PaymentBadge: React.FC<{ method?: string | null }> = ({
  method,
}) => {
  const val = (method || "").toUpperCase();
  const isCod = val === "COD";
  const classes = isCod
    ? "bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30"
    : "bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-500/15 dark:text-indigo-300 dark:border-indigo-500/30";
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 text-[11px] font-semibold tracking-wide rounded-md border whitespace-nowrap ${classes}`}
    >
      {isCod ? "COD" : val === "PREPAID" ? "Prepaid" : method || "—"}
    </span>
  );
};
