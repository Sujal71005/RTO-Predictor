import React, { useEffect, useState } from "react";
import {
  Ban,
  CheckCheck,
  CheckCircle2,
  CreditCard,
  MessageCircle,
  MoreVertical,
  Play,
  XCircle,
  Zap,
} from "lucide-react";
import { RiskBadge, formatINR } from "../components/RiskBadge";
import { Skeleton, TableSkeleton } from "../components/Skeleton";
import { PaymentBadge, StatusBadge, humanizeLabel } from "../components/StatusBadge";
import { useToast } from "../components/Toast";
import { MagneticButton } from "../components/ui/MagneticButton";
import { OriginAwareMenu } from "../components/ui/OriginAwareMenu";
import { SlidingSegmentedControl } from "../components/ui/SlidingSegmentedControl";
import { SquashToggle } from "../components/ui/SquashToggle";
import { apiClient, extractApiError } from "../services/api";
import type {
  InterventionItem,
  NotificationLogItem,
  SellerSettings,
} from "../types/api";

interface PlaybookTechnique {
  action: string;
  label: string;
  channel: string;
  template: string;
  buttons: string[];
  purpose: string;
}

const ACTION_OPTIONS = [
  "whatsapp_confirmation",
  "prepaid_nudge",
  "address_verification",
  "partial_advance",
  "sms_confirmation",
  "confirmation_call",
  "manual_review",
  "skip",
];

export const InterventionsPage: React.FC = () => {
  const toast = useToast();
  const [items, setItems] = useState<InterventionItem[]>([]);
  const [notifications, setNotifications] = useState<NotificationLogItem[]>([]);
  const [playbook, setPlaybook] = useState<PlaybookTechnique[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("");
  const [actionChoice, setActionChoice] = useState<Record<number, string>>({});
  const [autoTrigger, setAutoTrigger] = useState(false);
  const [mediumAutoTrigger, setMediumAutoTrigger] = useState(false);
  const [notifConfig, setNotifConfig] = useState<Record<string, any>>({});
  const [savingAuto, setSavingAuto] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    const params: Record<string, any> = {};
    if (statusFilter) params.execution_status = statusFilter;
    const [intRes, notifRes, pbRes, settingsRes] = await Promise.all([
      apiClient.get<InterventionItem[]>("/interventions", { params }),
      apiClient.get<NotificationLogItem[]>("/interventions/notifications"),
      apiClient.get<PlaybookTechnique[]>("/interventions/playbook"),
      apiClient.get<SellerSettings>("/settings"),
    ]);
    setItems(intRes.data);
    setNotifications(notifRes.data);
    setPlaybook(pbRes.data);
    const cfg = settingsRes.data.notification_config || {};
    setNotifConfig(cfg);
    setAutoTrigger(Boolean(cfg.auto_trigger_high_risk));
    setMediumAutoTrigger(Boolean(cfg.auto_trigger_medium_risk));
  };

  useEffect(() => {
    setLoading(true);
    load()
      .catch((err) => {
        const msg = extractApiError(err, "Failed to load interventions.");
        setError(msg);
        toast.error(msg);
      })
      .finally(() => setLoading(false));
  }, [statusFilter]);

  const handleToggleAutoTrigger = async () => {
    setSavingAuto(true);
    setError(null);
    const nextVal = !autoTrigger;
    try {
      const updatedCfg = { ...notifConfig, auto_trigger_high_risk: nextVal };
      await apiClient.put("/settings", { notification_config: updatedCfg });
      setNotifConfig(updatedCfg);
      setAutoTrigger(nextVal);
      toast.success(
        nextVal
          ? "Auto-trigger enabled for newly scored HIGH-risk orders."
          : "Auto-trigger disabled. Orders will await manual approval."
      );
    } catch (err: any) {
      const msg = extractApiError(err, "Failed to update auto-trigger setting.");
      setError(msg);
      toast.error(msg);
    } finally {
      setSavingAuto(false);
    }
  };

  const handleApprove = async (inter: InterventionItem) => {
    setError(null);
    const chosen = actionChoice[inter.id] || inter.recommended_action;
    try {
      await apiClient.post(`/interventions/${inter.id}/approve`, {
        approved_action: chosen,
        execute_now: true,
      });
      toast.success(
        `Executed ${humanizeLabel(chosen)} for order ${inter.external_order_id}.`
      );
      await load();
    } catch (err: any) {
      const msg = extractApiError(err, "Failed to execute intervention.");
      setError(msg);
      toast.error(msg);
    }
  };

  const handleSimulateReply = async (
    inter: InterventionItem,
    replyAction: string,
    label: string
  ) => {
    setError(null);
    try {
      await apiClient.post(`/interventions/${inter.id}/simulate-reply`, {
        reply_action: replyAction,
      });
      toast.success(
        `Simulated "${label}" reply for order ${inter.external_order_id}.`
      );
      await load();
    } catch (err: any) {
      const msg = extractApiError(err, "Failed to simulate customer reply.");
      setError(msg);
      toast.error(msg);
    }
  };

  const handleResponseUpdate = async (id: number, customer_response: string) => {
    try {
      await apiClient.patch(`/interventions/${id}/response`, {
        customer_response,
      });
      toast.success(`Response updated to ${humanizeLabel(customer_response)}.`);
      await load();
    } catch (err: any) {
      toast.error(extractApiError(err, "Failed to update response."));
    }
  };

  const handleOutcomeUpdate = async (orderId: number, outcome_status: string) => {
    try {
      await apiClient.put(`/orders/${orderId}/outcome`, { outcome_status });
      toast.success(`Outcome updated to ${humanizeLabel(outcome_status)}.`);
      await load();
    } catch (err: any) {
      toast.error(extractApiError(err, "Failed to update outcome."));
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Interventions &amp; Manual Review Queue
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-0.5">
            Trigger WhatsApp/SMS confirmations, prepaid nudges, address checks, or token advances
          </p>
        </div>
        <SlidingSegmentedControl
          size="sm"
          ariaLabel="Filter interventions by status"
          value={statusFilter}
          onChange={setStatusFilter}
          options={[
            { value: "", label: "All" },
            { value: "pending_approval", label: "Pending" },
            { value: "executed_dry_run", label: "Dry-Run" },
            { value: "executed_live", label: "Live" },
            { value: "skipped", label: "Skipped" },
          ]}
        />
      </div>

      {/* Auto-Trigger Control Toggle Card */}
      <div className="ui-card p-4 sm:p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-start gap-3.5 min-w-0">
          <div
            className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 transition-colors ${
              autoTrigger
                ? "bg-emerald-50 dark:bg-emerald-500/15 text-emerald-600 dark:text-emerald-400"
                : "bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400"
            }`}
          >
            <Zap className="w-5 h-5" />
          </div>
          <div className="space-y-0.5">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-sm font-semibold text-slate-900 dark:text-white">
                Auto-Trigger WhatsApp on HIGH RTO Risk
              </span>
              <span
                className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold tracking-wider uppercase border ${
                  autoTrigger
                    ? "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30"
                    : "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:border-slate-700"
                }`}
              >
                {autoTrigger ? "ON" : "OFF"}
              </span>
            </div>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              When enabled, newly scored HIGH-risk orders immediately dispatch the recommended message (honors dry-run mode &amp; consent guard; never auto-cancels).
            </p>
          </div>
        </div>

        <SquashToggle
          checked={autoTrigger}
          onChange={handleToggleAutoTrigger}
          disabled={savingAuto}
          ariaLabel="Toggle auto-trigger WhatsApp on HIGH RTO risk"
        />
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 text-rose-700 dark:text-rose-300 text-sm">
          {error}
        </div>
      )}

      {/* Multi-Technique RTO Playbook — Realistic WhatsApp Bubbles */}
      {playbook.length > 0 && (
        <details open className="ui-card overflow-hidden">
          <summary className="cursor-pointer px-5 py-4 flex items-center justify-between gap-2 text-sm font-semibold text-slate-900 dark:text-white hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors select-none">
            <span className="inline-flex items-center gap-2">
              <MessageCircle className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
              RTO Reduction Playbook ({playbook.length} Techniques &amp; Message Templates)
            </span>
            <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
              Click to toggle
            </span>
          </summary>

          <div className="p-5 pt-2 border-t border-slate-100 dark:border-slate-800/80 grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {playbook.map((t, idx) => (
              <div
                key={t.action}
                className="flex flex-col rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/60 overflow-hidden"
              >
                {/* Card Header */}
                <div className="px-4 py-3 border-b border-slate-200/70 dark:border-slate-800 flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-slate-900 dark:text-white truncate">
                      {t.label}
                    </div>
                    <div className="text-[11px] text-slate-500 dark:text-slate-400 line-clamp-1 mt-0.5">
                      {t.purpose}
                    </div>
                  </div>
                  <StatusBadge status={t.channel} />
                </div>

                {/* Mini Chat Canvas */}
                <div className="flex-1 p-3.5 bg-[#efeae2] dark:bg-[#0b141a] space-y-2">
                  <div className="ml-auto max-w-[94%] rounded-2xl rounded-tr-sm bg-[#dcf8c6] dark:bg-[#005c4b] text-slate-900 dark:text-[#e9edef] px-3 py-2.5 shadow-sm space-y-1.5">
                    <p className="text-[12px] leading-relaxed whitespace-pre-wrap">
                      {t.template}
                    </p>
                    <div className="flex items-center justify-end gap-1 text-[10px] text-slate-500 dark:text-emerald-100/70 tabular-nums">
                      <span>11:{String(12 + idx * 7).padStart(2, "0")} AM</span>
                      <CheckCheck className="w-3.5 h-3.5 text-sky-500 dark:text-sky-300" />
                    </div>
                  </div>

                  {t.buttons.length > 0 && (
                    <div className="flex flex-wrap justify-end gap-1.5">
                      {t.buttons.map((btn) => (
                        <span
                          key={btn}
                          className="inline-flex items-center px-3 py-1 rounded-full text-[11px] font-medium bg-white dark:bg-[#1f2c33] text-emerald-700 dark:text-emerald-300 border border-slate-200/80 dark:border-slate-700/80 shadow-sm"
                        >
                          {btn}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        </details>
      )}

      {/* Interventions Table */}
      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-40 w-full rounded-xl" />
          <TableSkeleton rows={5} cols={7} />
        </div>
      ) : (
        <div className="ui-card overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
              Intervention Queue
            </h2>
            <span className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
              {items.length} record{items.length === 1 ? "" : "s"}
            </span>
          </div>
          <div className="overflow-x-auto max-h-[540px]">
            <table className="w-full text-sm text-left">
              <thead className="sticky top-0 z-10">
                <tr>
                  <th className="ui-th">Order</th>
                  <th className="ui-th">Risk</th>
                  <th className="ui-th">Recommended</th>
                  <th className="ui-th">Technique / Execute</th>
                  <th className="ui-th">Status</th>
                  <th className="ui-th">Customer Response &amp; Simulator</th>
                  <th className="ui-th">Final Outcome</th>
                  <th className="ui-th text-right">Cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {items.map((it) => (
                  <tr
                    key={it.id}
                    className="hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors align-top"
                  >
                    <td className="px-3.5 py-3 whitespace-nowrap">
                      <div className="font-semibold text-slate-900 dark:text-slate-100">
                        {it.external_order_id}
                      </div>
                      <div className="flex items-center gap-1.5 mt-1 text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                        <span>{it.pincode}</span>
                        <span>·</span>
                        <PaymentBadge method={it.payment_method} />
                        <span>·</span>
                        <span>{formatINR(it.order_value)}</span>
                      </div>
                    </td>
                    <td className="px-3.5 py-3">
                      <RiskBadge category={it.risk_category} />
                    </td>
                    <td className="px-3.5 py-3">
                      <StatusBadge status={it.recommended_action} />
                    </td>
                    <td className="px-3.5 py-3">
                      {it.execution_status === "pending_approval" ? (
                        <div className="flex items-center gap-1.5">
                          <select
                            value={actionChoice[it.id] || it.recommended_action}
                            onChange={(e) =>
                              setActionChoice({
                                ...actionChoice,
                                [it.id]: e.target.value,
                              })
                            }
                            className="ui-input px-2 py-1.5 text-xs max-w-[175px]"
                          >
                            {ACTION_OPTIONS.map((opt) => (
                              <option key={opt} value={opt}>
                                {humanizeLabel(opt)}
                              </option>
                            ))}
                          </select>
                          <MagneticButton maxOffset={4}>
                            <button
                              onClick={() => handleApprove(it)}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-xs font-medium whitespace-nowrap transition-colors"
                            >
                              <Play className="w-3 h-3" />
                              Execute
                            </button>
                          </MagneticButton>
                        </div>
                      ) : (
                        <div className="flex flex-col items-start gap-1">
                          <StatusBadge
                            status={
                              it.executed_action ||
                              it.approved_action ||
                              it.recommended_action
                            }
                          />
                          <StatusBadge status={it.provider_mode} />
                        </div>
                      )}
                    </td>
                    <td className="px-3.5 py-3">
                      <StatusBadge status={it.execution_status} />
                    </td>
                    <td className="px-3.5 py-3 space-y-2 min-w-[205px]">
                      <div className="space-y-1">
                        <StatusBadge status={it.customer_response} />
                        <select
                          aria-label="Update customer response"
                          value={it.customer_response}
                          onChange={(e) =>
                            handleResponseUpdate(it.id, e.target.value)
                          }
                          className="ui-input px-2 py-1 text-xs w-full"
                        >
                          <option value="awaiting_response">Awaiting Reply</option>
                          <option value="confirmed">Confirmed</option>
                          <option value="converted_to_prepaid">Converted to Prepaid</option>
                          <option value="cancelled_by_customer">Cancelled by Customer</option>
                          <option value="no_response">No Response</option>
                          <option value="not_applicable">Not Applicable</option>
                        </select>
                      </div>
                      {it.execution_status.startsWith("executed") && (
                        <div className="flex flex-wrap items-center gap-1">
                          <button
                            type="button"
                            onClick={() =>
                              handleSimulateReply(it, "confirm_order", "Confirm")
                            }
                            className="text-[11px] font-medium px-2 py-0.5 rounded-full border border-emerald-200 dark:border-emerald-500/30 bg-emerald-50 dark:bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-100 dark:hover:bg-emerald-500/20 transition-colors"
                          >
                            Confirm
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              handleSimulateReply(
                                it,
                                "convert_to_prepaid",
                                "Prepaid"
                              )
                            }
                            className="text-[11px] font-medium px-2 py-0.5 rounded-full border border-indigo-200 dark:border-indigo-500/30 bg-indigo-50 dark:bg-indigo-500/10 text-indigo-700 dark:text-indigo-300 hover:bg-indigo-100 dark:hover:bg-indigo-500/20 transition-colors"
                          >
                            Prepaid
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              handleSimulateReply(it, "cancel_order", "Cancel")
                            }
                            className="text-[11px] font-medium px-2 py-0.5 rounded-full border border-amber-200 dark:border-amber-500/30 bg-amber-50 dark:bg-amber-500/10 text-amber-700 dark:text-amber-300 hover:bg-amber-100 dark:hover:bg-amber-500/20 transition-colors"
                          >
                            Cancel
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              handleSimulateReply(it, "opt_out", "Opt-Out")
                            }
                            className="text-[11px] font-medium px-2 py-0.5 rounded-full border border-rose-200 dark:border-rose-500/30 bg-rose-50 dark:bg-rose-500/10 text-rose-700 dark:text-rose-300 hover:bg-rose-100 dark:hover:bg-rose-500/20 transition-colors"
                          >
                            Opt-Out
                          </button>
                          <OriginAwareMenu
                            align="right"
                            widthClass="w-48"
                            trigger={(props) => (
                              <button
                                type="button"
                                {...props}
                                aria-label="More reply simulator actions"
                                className="p-1 rounded-md text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                              >
                                <MoreVertical className="w-3.5 h-3.5" />
                              </button>
                            )}
                            items={[
                              {
                                id: "confirm",
                                label: "Simulate Confirm",
                                icon: <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />,
                                onSelect: () => handleSimulateReply(it, "confirm_order", "Confirm"),
                              },
                              {
                                id: "prepaid",
                                label: "Simulate Prepaid",
                                icon: <CreditCard className="w-3.5 h-3.5 text-indigo-500" />,
                                onSelect: () => handleSimulateReply(it, "convert_to_prepaid", "Prepaid"),
                              },
                              {
                                id: "cancel",
                                label: "Simulate Cancel",
                                icon: <XCircle className="w-3.5 h-3.5 text-amber-500" />,
                                onSelect: () => handleSimulateReply(it, "cancel_order", "Cancel"),
                              },
                              {
                                id: "opt_out",
                                label: "Simulate Opt-Out",
                                icon: <Ban className="w-3.5 h-3.5" />,
                                danger: true,
                                dividerBefore: true,
                                onSelect: () => handleSimulateReply(it, "opt_out", "Opt-Out"),
                              },
                            ]}
                          />
                        </div>
                      )}
                    </td>
                    <td className="px-3.5 py-3">
                      <div className="flex flex-col items-start gap-1.5">
                        <StatusBadge status={it.order_outcome} />
                        <select
                          aria-label="Update order outcome"
                          value={it.order_outcome}
                          onChange={(e) =>
                            handleOutcomeUpdate(it.order_id, e.target.value)
                          }
                          className="ui-input px-2 py-1 text-xs"
                        >
                          <option value="pending">Pending</option>
                          <option value="delivered">Delivered</option>
                          <option value="rto">RTO</option>
                          <option value="cancelled_pre_shipment">
                            Cancelled Pre-Ship
                          </option>
                        </select>
                      </div>
                    </td>
                    <td className="px-3.5 py-3 text-right text-xs font-semibold tabular-nums text-slate-700 dark:text-slate-300 whitespace-nowrap">
                      {formatINR(it.intervention_cost)}
                    </td>
                  </tr>
                ))}
                {items.length === 0 && (
                  <tr>
                    <td
                      colSpan={8}
                      className="px-6 py-10 text-center text-sm text-slate-500 dark:text-slate-400"
                    >
                      No interventions queued yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Notification Dispatch Audit Log */}
      <div className="ui-card overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
            Notification Dispatch Audit Log
          </h2>
          <span className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
            {notifications.length} event{notifications.length === 1 ? "" : "s"}
          </span>
        </div>
        <div className="overflow-x-auto max-h-96">
          <table className="w-full text-xs text-left">
            <thead className="sticky top-0 z-10">
              <tr>
                <th className="ui-th">Channel</th>
                <th className="ui-th">Provider</th>
                <th className="ui-th">Mode</th>
                <th className="ui-th">Recipient</th>
                <th className="ui-th">Status</th>
                <th className="ui-th">Message</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {notifications.map((n) => (
                <tr
                  key={n.id}
                  className="hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors"
                >
                  <td className="px-3.5 py-2.5">
                    <StatusBadge status={n.channel} />
                  </td>
                  <td className="px-3.5 py-2.5 text-slate-700 dark:text-slate-300 font-medium">
                    {humanizeLabel(n.provider)}
                  </td>
                  <td className="px-3.5 py-2.5">
                    <StatusBadge status={n.is_dry_run ? "dry_run" : "live"} />
                  </td>
                  <td className="px-3.5 py-2.5 tabular-nums text-slate-600 dark:text-slate-300 whitespace-nowrap">
                    {n.recipient}
                  </td>
                  <td className="px-3.5 py-2.5">
                    <StatusBadge status={n.delivery_status} />
                  </td>
                  <td
                    className="px-3.5 py-2.5 max-w-md truncate text-slate-600 dark:text-slate-300"
                    title={n.message_body}
                  >
                    {n.message_body}
                  </td>
                </tr>
              ))}
              {notifications.length === 0 && (
                <tr>
                  <td
                    colSpan={6}
                    className="px-6 py-8 text-center text-slate-500 dark:text-slate-400"
                  >
                    No notifications dispatched yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
