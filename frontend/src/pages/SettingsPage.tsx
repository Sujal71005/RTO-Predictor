import React, { useEffect, useRef, useState } from "react";
import {
  Activity,
  Cpu,
  Loader2,
  Plug,
  Save,
  Sparkles,
} from "lucide-react";
import { Skeleton, TableSkeleton } from "../components/Skeleton";
import { StatusBadge, humanizeLabel } from "../components/StatusBadge";
import { useToast } from "../components/Toast";
import { MagneticButton } from "../components/ui/MagneticButton";
import { SquashToggle } from "../components/ui/SquashToggle";
import { apiClient, extractApiError } from "../services/api";
import type { ModelRegistryItem, SellerSettings } from "../types/api";

export const SettingsPage: React.FC = () => {
  const toast = useToast();
  const [settings, setSettings] = useState<SellerSettings | null>(null);
  const [models, setModels] = useState<ModelRegistryItem[]>([]);
  const [monitoring, setMonitoring] = useState<any>(null);
  const [integrationStatus, setIntegrationStatus] = useState<any>(null);
  const [saving, setSaving] = useState(false);
  const [training, setTraining] = useState(false);
  const [applyingThresholds, setApplyingThresholds] = useState(false);
  const [simulatingPlatform, setSimulatingPlatform] = useState<string | null>(null);
  const [simResult, setSimResult] = useState<any>(null);
  const [testingChannel, setTestingChannel] = useState<string | null>(null);
  const [notifTestResult, setNotifTestResult] = useState<any>(null);
  const [testRecipient, setTestRecipient] = useState("");
  const [savingWhatsApp, setSavingWhatsApp] = useState(false);
  const deliveryPollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const stopDeliveryPolling = () => {
    if (deliveryPollRef.current) {
      clearInterval(deliveryPollRef.current);
      deliveryPollRef.current = null;
    }
  };

  useEffect(() => () => stopDeliveryPolling(), []);

  const refreshDeliveryStatus = async (providerMessageId?: string) => {
    const id = providerMessageId || notifTestResult?.provider_message_id;
    if (!id) return null;
    const res = await apiClient.get<any[]>("/interventions/notifications", {
      params: { provider_message_id: id, limit: 1 },
    });
    const latest = res.data?.[0];
    if (latest) setNotifTestResult((current: any) => ({ ...current, delivery_status: latest.delivery_status, error_message: latest.error_message }));
    return latest;
  };

  const startDeliveryPolling = (providerMessageId: string) => {
    stopDeliveryPolling();
    const started = Date.now();
    deliveryPollRef.current = setInterval(async () => {
      try {
        const latest = await refreshDeliveryStatus(providerMessageId);
        if (latest && ["delivered", "read", "failed"].includes(latest.delivery_status)) stopDeliveryPolling();
        if (Date.now() - started >= 30000) stopDeliveryPolling();
      } catch { /* keep the accepted result visible; polling will time out */ }
    }, 2000);
  };

  const loadAll = async () => {
    const [setRes, modRes, monRes, intRes] = await Promise.all([
      apiClient.get<SellerSettings>("/settings"),
      apiClient.get<ModelRegistryItem[]>("/ml/models"),
      apiClient.get("/ml/monitoring"),
      apiClient.get("/integrations/status"),
    ]);
    setSettings(setRes.data);
    setModels(modRes.data);
    setMonitoring(monRes.data);
    setIntegrationStatus(intRes.data);
  };

  useEffect(() => {
    loadAll().catch((err) =>
      toast.error(extractApiError(err, "Failed to load settings."))
    );
  }, []);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    setSaving(true);
    try {
      const res = await apiClient.put<SellerSettings>("/settings", {
        business_name: settings.business_name,
        low_risk_threshold: settings.low_risk_threshold,
        high_risk_threshold: settings.high_risk_threshold,
        thresholds_are_provisional: settings.thresholds_are_provisional,
        cost_assumptions: settings.cost_assumptions,
        notification_config: settings.notification_config,
      });
      setSettings(res.data);
      toast.success("Settings saved successfully.");
    } catch (err: any) {
      toast.error(extractApiError(err, "Failed to update settings."));
    } finally {
      setSaving(false);
    }
  };

  const handleRetrain = async () => {
    setTraining(true);
    try {
      const res = await apiClient.post<ModelRegistryItem>("/ml/train", {
        notes: "Manual retrain with Platt calibration & cost-driven threshold tuning",
        activate_if_valid: true,
      });
      toast.success(
        `Trained model ${res.data.version} (${res.data.algorithm}) on ${res.data.training_rows} rows.`
      );
      await loadAll();
    } catch (err: any) {
      toast.error(extractApiError(err, "Training failed."));
    } finally {
      setTraining(false);
    }
  };

  const handleApplyRecommendedThresholds = async (modelId: number) => {
    setApplyingThresholds(true);
    try {
      const res = await apiClient.post(`/ml/models/${modelId}/apply-thresholds`);
      toast.success(
        `Applied thresholds: Low < ${(res.data.low_risk_threshold * 100).toFixed(0)}%, High ≥ ${(res.data.high_risk_threshold * 100).toFixed(0)}%.`
      );
      await loadAll();
    } catch (err: any) {
      toast.error(extractApiError(err, "Could not apply recommended thresholds."));
    } finally {
      setApplyingThresholds(false);
    }
  };

  const handleSimulateWebhook = async (platform: "shopify" | "woocommerce") => {
    setSimulatingPlatform(platform);
    setSimResult(null);
    try {
      const res = await apiClient.post("/integrations/simulate-webhook", {
        platform,
        pincode: platform === "shopify" ? "403001" : "800001",
        order_value: platform === "shopify" ? 1899 : 2499,
        payment_method: "COD",
        product_category: platform === "shopify" ? "Footwear" : "Electronics Accessories",
      });
      setSimResult(res.data);
      toast.success(
        `Simulated ${platform} webhook verified (HMAC OK) for ${res.data.external_order_id}.`
      );
    } catch (err: any) {
      toast.error(extractApiError(err, `Failed to simulate ${platform} webhook.`));
    } finally {
      setSimulatingPlatform(null);
    }
  };

  const handleTestNotification = async (channel: "whatsapp" | "sms" | "call", sendLive = false) => {
    if (!testRecipient.trim()) {
      toast.error("Enter a recipient phone number before testing.");
      return;
    }
    if (sendLive && !window.confirm("Send one live WhatsApp Sandbox test to this recipient?")) return;
    setTestingChannel(channel);
    stopDeliveryPolling();
    setNotifTestResult(null);
    try {
      const res = await apiClient.post("/integrations/test-notification", {
        channel,
        recipient: testRecipient.trim(),
        send_live: sendLive,
      });
      setNotifTestResult(res.data);
      if (sendLive && res.data.provider_message_id && res.data.delivery_status === "sent") {
        startDeliveryPolling(res.data.provider_message_id);
      }
      toast.success(`${humanizeLabel(channel)} ${sendLive ? "live test requested" : "dry-run test completed"}.`);
    } catch (err: any) {
      toast.error(extractApiError(err, `Failed to test ${channel} notification.`));
    } finally {
      setTestingChannel(null);
    }
  };

  const saveWhatsAppConfig = async (next: Record<string, any>) => {
    if (!settings) return;
    setSavingWhatsApp(true);
    try {
      const res = await apiClient.put<SellerSettings>("/settings", {
        notification_config: { ...settings.notification_config, ...next },
      });
      setSettings(res.data);
      toast.success("WhatsApp settings saved.");
    } catch (err: any) {
      toast.error(extractApiError(err, "Failed to save WhatsApp settings."));
    } finally {
      setSavingWhatsApp(false);
    }
  };

  const handleActivate = async (modelId: number) => {
    try {
      await apiClient.post(`/ml/models/${modelId}/activate`);
      toast.success("Model version activated.");
      await loadAll();
    } catch (err: any) {
      toast.error(extractApiError(err, "Failed to activate model."));
    }
  };

  if (!settings) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-7 w-72" />
        <Skeleton className="h-56 w-full rounded-xl" />
        <TableSkeleton rows={3} cols={5} />
      </div>
    );
  }

  const activeModel = models.find((m) => m.is_active) || models[0];
  const calReport = activeModel?.calibration_report;
  const recThresh = calReport?.recommended_thresholds;
  const whatsappConfig = settings.notification_config || {};

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Settings, ML Calibration &amp; Integrations
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-0.5">
            Configure risk thresholds, cost assumptions, retrain calibrated models, and test store integrations
          </p>
        </div>
        <MagneticButton disabled={training}>
          <button
            onClick={handleRetrain}
            disabled={training}
            className="inline-flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm font-medium shadow-sm shadow-indigo-600/20 disabled:opacity-50 transition-colors"
          >
            {training ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Sparkles className="w-4 h-4" />
            )}
            {training ? "Training & Calibrating..." : "Train / Retrain Model"}
          </button>
        </MagneticButton>
      </div>

      {/* Seller Profile & Thresholds Form */}
      <form onSubmit={handleSaveSettings} className="ui-card p-5 space-y-5">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
          Seller Profile, Risk Thresholds &amp; Cost Assumptions
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1.5">
              Business Name
            </label>
            <input
              value={settings.business_name}
              onChange={(e) =>
                setSettings({ ...settings, business_name: e.target.value })
              }
              className="ui-input w-full px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1.5">
              Low-Risk Threshold (0–1)
            </label>
            <input
              type="number"
              step="0.01"
              min="0.05"
              max="0.90"
              value={settings.low_risk_threshold}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  low_risk_threshold: Number(e.target.value),
                })
              }
              className="ui-input w-full px-3 py-2 text-sm tabular-nums"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1.5">
              High-Risk Threshold (0–1)
            </label>
            <input
              type="number"
              step="0.01"
              min="0.10"
              max="0.95"
              value={settings.high_risk_threshold}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  high_risk_threshold: Number(e.target.value),
                })
              }
              className="ui-input w-full px-3 py-2 text-sm tabular-nums"
            />
          </div>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
          {[
            ["forward_shipping_cost", "Forward Shipping (INR)"],
            ["reverse_shipping_cost", "Reverse Shipping (INR)"],
            ["packaging_cost", "Packaging (INR)"],
            ["operational_handling_cost", "Handling (INR)"],
          ].map(([key, label]) => (
            <div key={key}>
              <label className="block font-medium text-slate-600 dark:text-slate-400 mb-1.5">
                {label}
              </label>
              <input
                type="number"
                step="1"
                value={settings.cost_assumptions?.[key] ?? 0}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    cost_assumptions: {
                      ...settings.cost_assumptions,
                      [key]: Number(e.target.value),
                    },
                  })
                }
                className="ui-input w-full px-3 py-1.5 text-sm tabular-nums"
              />
            </div>
          ))}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-100 dark:border-slate-800">
          <div className="flex items-center gap-3">
            <SquashToggle
              size="sm"
              checked={settings.thresholds_are_provisional}
              onChange={() =>
                setSettings({
                  ...settings,
                  thresholds_are_provisional: !settings.thresholds_are_provisional,
                })
              }
              ariaLabel="Mark risk thresholds as provisional"
            />
            <span className="text-xs text-slate-600 dark:text-slate-400">
              Mark risk thresholds as provisional until tuned on live outcomes
            </span>
          </div>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 px-4 py-2 bg-slate-900 dark:bg-indigo-600 hover:bg-slate-800 dark:hover:bg-indigo-700 text-white rounded-lg text-xs font-semibold disabled:opacity-50 transition-colors"
          >
            {saving ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Save className="w-3.5 h-3.5" />
            )}
            {saving ? "Saving..." : "Save Settings"}
          </button>
        </div>
      </form>

      {/* Calibration & Threshold Tuning */}
      {activeModel && calReport && (
        <div className="ui-card p-5 border-indigo-200 dark:border-indigo-500/30 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Cpu className="w-4 h-4 text-indigo-500" />
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                Probability Calibration &amp; Threshold Tuning ({activeModel.version})
              </h2>
            </div>
            {recThresh && (
              <MagneticButton disabled={applyingThresholds} maxOffset={5}>
                <button
                  onClick={() => handleApplyRecommendedThresholds(activeModel.id)}
                  disabled={applyingThresholds}
                  className="px-3.5 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg text-xs font-semibold disabled:opacity-50 transition-colors"
                >
                  {applyingThresholds
                    ? "Applying..."
                    : `Apply Recommended (${(recThresh.low_risk_threshold * 100).toFixed(0)}% / ${(recThresh.high_risk_threshold * 100).toFixed(0)}%)`}
                </button>
              </MagneticButton>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
            <div className="p-3.5 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800">
              <div className="text-slate-500 dark:text-slate-400">
                Calibration Method
              </div>
              <div className="font-semibold text-slate-900 dark:text-white mt-1">
                {humanizeLabel(calReport.method || "platt_sigmoid")} (
                {calReport.calibration_applied ? "Active" : "Raw Retained"})
              </div>
              <div className="text-slate-600 dark:text-slate-400 mt-1 tabular-nums">
                Raw Brier: <strong>{calReport.uncalibrated_brier_score ?? "N/A"}</strong>{" "}
                · Calibrated: <strong>{calReport.calibrated_brier_score ?? "N/A"}</strong>
              </div>
            </div>

            {recThresh && (
              <>
                <div className="p-3.5 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800">
                  <div className="text-slate-500 dark:text-slate-400">
                    Recommended Cutoffs
                  </div>
                  <div className="font-semibold text-slate-900 dark:text-white mt-1 tabular-nums">
                    Low &lt; {(recThresh.low_risk_threshold * 100).toFixed(0)}% · High &ge;{" "}
                    {(recThresh.high_risk_threshold * 100).toFixed(0)}%
                  </div>
                  <div className="text-slate-600 dark:text-slate-400 mt-1 tabular-nums">
                    Precision: <strong>{recThresh.holdout_operating_point?.flagged_precision}</strong>{" "}
                    · Recall: <strong>{recThresh.holdout_operating_point?.flagged_recall}</strong>
                  </div>
                </div>
                <div className="p-3.5 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800">
                  <div className="text-slate-500 dark:text-slate-400">
                    Holdout Tier Mix
                  </div>
                  <div className="font-semibold text-slate-900 dark:text-white mt-1 tabular-nums">
                    Low {recThresh.holdout_operating_point?.low_risk_share_pct}% / Med{" "}
                    {recThresh.holdout_operating_point?.medium_risk_share_pct}% / High{" "}
                    {recThresh.holdout_operating_point?.high_risk_share_pct}%
                  </div>
                  <div className="text-slate-600 dark:text-slate-400 mt-1 tabular-nums">
                    Net Benefit / 100 orders:{" "}
                    <strong>
                      ₹{recThresh.holdout_operating_point?.holdout_expected_net_benefit_per_100_orders}
                    </strong>
                  </div>
                </div>
              </>
            )}
          </div>

          <p className="text-xs text-slate-500 dark:text-slate-400 italic leading-relaxed">
            {calReport.note} {recThresh?.assumptions?.note}
          </p>

          {calReport.bins?.length > 0 && (
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
              <div className="px-3.5 py-2 bg-slate-50 dark:bg-slate-900/80 text-xs font-semibold text-slate-700 dark:text-slate-200 border-b border-slate-200 dark:border-slate-800">
                Reliability Calibration Curve (Holdout Quantile Bins)
              </div>
              <table className="w-full text-xs text-left">
                <thead>
                  <tr>
                    <th className="ui-th py-2">Bin</th>
                    <th className="ui-th py-2">Mean Predicted Prob</th>
                    <th className="ui-th py-2">Observed RTO Rate</th>
                    <th className="ui-th py-2">Gap</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                  {calReport.bins.map((b: any, idx: number) => (
                    <tr key={idx}>
                      <td className="px-3.5 py-2 font-medium">Bin {idx + 1}</td>
                      <td className="px-3.5 py-2 tabular-nums">
                        {(b.mean_predicted_prob * 100).toFixed(1)}%
                      </td>
                      <td className="px-3.5 py-2 tabular-nums">
                        {(b.observed_rto_rate * 100).toFixed(1)}%
                      </td>
                      <td className="px-3.5 py-2 tabular-nums">
                        {((b.mean_predicted_prob - b.observed_rto_rate) * 100).toFixed(1)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Monitoring & Drift Alerts */}
      {monitoring && (
        <div className="ui-card p-5 space-y-2.5">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-emerald-500" />
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
              Model Monitoring &amp; Drift Alerts
            </h2>
          </div>
          <div className="text-xs text-slate-600 dark:text-slate-400 flex flex-wrap gap-x-4 gap-y-1 tabular-nums">
            <span>
              Active Model:{" "}
              <strong className="text-slate-900 dark:text-slate-100">
                {monitoring.active_model_version || "None"}
              </strong>
            </span>
            <span>
              Total Predictions:{" "}
              <strong className="text-slate-900 dark:text-slate-100">
                {monitoring.total_predictions}
              </strong>
            </span>
            <span>
              Realized Outcomes:{" "}
              <strong className="text-slate-900 dark:text-slate-100">
                {monitoring.realized_outcomes_count}
              </strong>
            </span>
          </div>
          {monitoring.alerts?.length > 0 && (
            <ul className="list-disc pl-5 text-xs text-amber-700 dark:text-amber-300 space-y-1 pt-1">
              {monitoring.alerts.map((a: string, i: number) => (
                <li key={i}>{a}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Active Model Evaluation */}
      {activeModel && (
        <div className="ui-card p-5 space-y-4">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
            Active Model Evaluation &amp; Fairness Audit ({activeModel.version} —{" "}
            {activeModel.algorithm})
          </h2>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3 text-xs">
            {[
              { label: "ROC-AUC", val: activeModel.metrics?.test?.roc_auc ?? "N/A" },
              { label: "PR-AUC", val: activeModel.metrics?.test?.pr_auc ?? "N/A" },
              { label: "F1 Score", val: activeModel.metrics?.test?.f1_score ?? "N/A" },
              {
                label: "Precision / Recall",
                val: `${activeModel.metrics?.test?.precision ?? "—"} / ${
                  activeModel.metrics?.test?.recall ?? "—"
                }`,
              },
              {
                label: "Brier Score",
                val: activeModel.metrics?.test?.brier_score ?? "N/A",
              },
            ].map((m) => (
              <div
                key={m.label}
                className="p-3 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800"
              >
                <div className="text-slate-500 dark:text-slate-400">{m.label}</div>
                <div className="text-sm font-bold tabular-nums text-slate-900 dark:text-white mt-0.5">
                  {m.val}
                </div>
              </div>
            ))}
          </div>

          <div className="space-y-2">
            <div className="text-xs font-semibold text-slate-700 dark:text-slate-300">
              Candidate Model Validation Comparison
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
              {Object.entries(activeModel.candidate_comparison || {}).map(
                ([name, info]: [string, any]) => (
                  <div
                    key={name}
                    className="p-3 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800 space-y-1"
                  >
                    <div className="font-semibold text-slate-900 dark:text-slate-100">
                      {name}
                    </div>
                    <div className="text-slate-600 dark:text-slate-400 tabular-nums">
                      ROC-AUC: {info.validation_metrics?.roc_auc} · PR-AUC:{" "}
                      {info.validation_metrics?.pr_auc} · Brier:{" "}
                      {info.validation_metrics?.brier_score}
                    </div>
                  </div>
                )
              )}
            </div>
          </div>

          <div className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
            <strong className="text-slate-800 dark:text-slate-200">
              Fairness Safeguards:
            </strong>{" "}
            {(activeModel.fairness_report?.safeguards_active || []).join(" • ")}
          </div>
        </div>
      )}

      {/* Model Registry History */}
      <div className="ui-card overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
            Model Registry History
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr>
                <th className="ui-th">Version</th>
                <th className="ui-th">Algorithm</th>
                <th className="ui-th">Rows (Tr / Va / Te)</th>
                <th className="ui-th">Data Type</th>
                <th className="ui-th">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {models.map((m) => (
                <tr
                  key={m.id}
                  className="hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors"
                >
                  <td className="px-3.5 py-3 font-semibold font-mono text-slate-900 dark:text-slate-100">
                    {m.version}
                  </td>
                  <td className="px-3.5 py-3 text-slate-700 dark:text-slate-300">
                    {m.algorithm}
                  </td>
                  <td className="px-3.5 py-3 tabular-nums text-slate-600 dark:text-slate-400">
                    {m.training_rows} / {m.validation_rows} / {m.test_rows}
                  </td>
                  <td className="px-3.5 py-3">
                    <StatusBadge
                      status={m.is_synthetic_demo ? "demo_seed" : "csv_upload"}
                      label={m.is_synthetic_demo ? "Store Data" : "Seller Data"}
                    />
                  </td>
                  <td className="px-3.5 py-3">
                    {m.is_active ? (
                      <StatusBadge status="connected" label="Active" />
                    ) : (
                      <button
                        onClick={() => handleActivate(m.id)}
                        className="text-indigo-600 dark:text-indigo-400 hover:underline font-medium"
                      >
                        Activate
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* External Integrations */}
      {integrationStatus && (
        <div className="ui-card p-5 space-y-4 text-xs">
          <div>
            <div className="flex items-center gap-2">
              <Plug className="w-4 h-4 text-indigo-500" />
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                External Integrations, Webhook Simulator &amp; Notification Testing
              </h2>
            </div>
            <p className="text-slate-500 dark:text-slate-400 mt-1">
              Defaults safely to dry-run mode until real provider credentials are set in{" "}
              <code className="px-1 py-0.5 rounded bg-slate-100 dark:bg-slate-800">.env</code>.
              Secrets are never exposed to the browser.
            </p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
            <div className="p-4 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <strong className="text-slate-900 dark:text-white">
                  Shopify Adapter
                </strong>
                <StatusBadge status={integrationStatus.shopify?.status} />
              </div>
              <div className="text-slate-500 dark:text-slate-400">
                Webhook:{" "}
                <code className="text-[11px]">{integrationStatus.shopify?.webhook_endpoint}</code>
              </div>
              <button
                type="button"
                onClick={() => handleSimulateWebhook("shopify")}
                disabled={simulatingPlatform !== null}
                className="px-3 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg font-medium disabled:opacity-50 transition-colors"
              >
                {simulatingPlatform === "shopify"
                  ? "Simulating..."
                  : "Simulate Shopify Webhook (HMAC)"}
              </button>
            </div>
            <div className="p-4 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800 space-y-2.5">
              <div className="flex items-center justify-between gap-2"><strong className="text-slate-900 dark:text-white">Twilio Voice Call</strong><StatusBadge status={integrationStatus.call?.mode || "dry_run"} /></div>
              <div className="text-slate-500 dark:text-slate-400">Provider: {humanizeLabel(integrationStatus.call?.provider || "dry_run")} · Credentials: <strong>{integrationStatus.call?.credentials_configured ? "Configured" : "Not set"}</strong></div>
              <button type="button" onClick={() => handleTestNotification("call")} disabled={testingChannel !== null} className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg font-medium disabled:opacity-50 transition-colors">{testingChannel === "call" ? "Testing..." : "Test Call (Dry-Run)"}</button>
            </div>

            <div className="p-4 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <strong className="text-slate-900 dark:text-white">
                  WooCommerce Adapter
                </strong>
                <StatusBadge status={integrationStatus.woocommerce?.status} />
              </div>
              <div className="text-slate-500 dark:text-slate-400">
                Webhook:{" "}
                <code className="text-[11px]">
                  {integrationStatus.woocommerce?.webhook_endpoint}
                </code>
              </div>
              <button
                type="button"
                onClick={() => handleSimulateWebhook("woocommerce")}
                disabled={simulatingPlatform !== null}
                className="px-3 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg font-medium disabled:opacity-50 transition-colors"
              >
                {simulatingPlatform === "woocommerce"
                  ? "Simulating..."
                  : "Simulate WooCommerce Webhook (HMAC)"}
              </button>
            </div>

            <div className="p-4 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <strong className="text-slate-900 dark:text-white">
                  WhatsApp Cloud API
                </strong>
                <StatusBadge status={integrationStatus.whatsapp?.mode || "dry_run"} />
              </div>
              <div className="text-slate-500 dark:text-slate-400">
                Provider: {humanizeLabel(integrationStatus.whatsapp?.provider || "dry_run")}{" "}
                · Credentials:{" "}
                <strong>{integrationStatus.whatsapp?.credentials_configured ? "Configured" : "Not set"}</strong>
              </div>
              <button
                type="button"
                onClick={() => handleTestNotification("whatsapp")}
                disabled={testingChannel !== null}
                className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg font-medium disabled:opacity-50 transition-colors"
              >
                {testingChannel === "whatsapp" ? "Testing..." : "Test WhatsApp (Dry-Run)"}
              </button>
              <div className="pt-2 border-t border-slate-200 dark:border-slate-800 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-slate-700 dark:text-slate-300">WhatsApp enabled</span>
                  <SquashToggle checked={Boolean(whatsappConfig.whatsapp_enabled)} disabled={savingWhatsApp}
                    ariaLabel="Enable WhatsApp notifications" size="sm"
                    onChange={() => saveWhatsAppConfig({ whatsapp_enabled: !whatsappConfig.whatsapp_enabled })} />
                </div>
                <label className="block text-slate-700 dark:text-slate-300">
                  <span className="block mb-1">Delivery mode</span>
                  <select value={whatsappConfig.whatsapp_mode === "live" ? "live" : "dry_run"} disabled={savingWhatsApp}
                    onChange={(e) => saveWhatsAppConfig({ whatsapp_mode: e.target.value })}
                    className="ui-input w-full px-3 py-2">
                    <option value="dry_run">Dry-run (safe)</option>
                    <option value="live">Live</option>
                  </select>
                </label>
                <div className="text-slate-500 dark:text-slate-400">
                  Provider: <strong>{humanizeLabel(integrationStatus.whatsapp?.provider || "dry_run")}</strong>
                  {" · "}Credentials: <strong>{integrationStatus.whatsapp?.credentials_configured ? "Configured" : "Not set"}</strong>
                </div>
                <label className="block text-slate-700 dark:text-slate-300">
                  <span className="block mb-1">Test recipient</span>
                  <input value={testRecipient} onChange={(e) => setTestRecipient(e.target.value)}
                    placeholder="+919876543210" className="ui-input w-full px-3 py-2" inputMode="tel" />
                </label>
                <button type="button" onClick={() => handleTestNotification("whatsapp", true)}
                  disabled={testingChannel !== null || !whatsappConfig.whatsapp_enabled || whatsappConfig.whatsapp_mode !== "live"}
                  className="px-3 py-1.5 bg-amber-600 hover:bg-amber-700 text-white rounded-lg font-medium disabled:opacity-50 transition-colors">
                  {testingChannel === "whatsapp" ? "Testing..." : "Send Live WhatsApp Test"}
                </button>
                <p className="text-[11px] text-slate-500 dark:text-slate-400">
                  Live testing requires WhatsApp enabled and Live mode. Confirmation is required before sending.
                </p>
              </div>
            </div>

            <div className="p-4 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <strong className="text-slate-900 dark:text-white">
                  Twilio SMS API
                </strong>
                <StatusBadge status={integrationStatus.sms?.mode || "dry_run"} />
              </div>
              <div className="text-slate-500 dark:text-slate-400">
                Provider: {humanizeLabel(integrationStatus.sms?.provider || "dry_run")}{" "}
                · Credentials:{" "}
                <strong>{integrationStatus.sms?.credentials_configured ? "Configured" : "Not set"}</strong>
              </div>
              <button
                type="button"
                onClick={() => handleTestNotification("sms")}
                disabled={testingChannel !== null}
                className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg font-medium disabled:opacity-50 transition-colors"
              >
                {testingChannel === "sms" ? "Testing..." : "Test SMS (Dry-Run)"}
              </button>
            </div>
          </div>

          {simResult && (
            <div className="p-3.5 bg-indigo-50 dark:bg-indigo-500/10 border border-indigo-200 dark:border-indigo-500/30 rounded-xl text-indigo-900 dark:text-indigo-200 leading-relaxed">
              <strong>Webhook Test Result ({simResult.platform}):</strong> HMAC Verified ={" "}
              <strong>{String(simResult.hmac_verified)}</strong> ({simResult.hmac_signature_preview}) · Order{" "}
              <strong>{simResult.external_order_id}</strong> (pincode {simResult.pincode}, {simResult.payment_method}) · Risk:{" "}
              <strong>{simResult.risk_category || "Not scored yet"}</strong>
              {simResult.rto_probability !== null && simResult.rto_probability !== undefined && (
                <> ({(simResult.rto_probability * 100).toFixed(1)}% RTO probability)</>
              )}
              {simResult.suggested_action && <> · Suggested: {humanizeLabel(simResult.suggested_action)}</>}
            </div>
          )}

          {notifTestResult && (() => {
            const status = notifTestResult.is_dry_run ? "simulated" : notifTestResult.delivery_status;
            const terminal = ["delivered", "read", "failed"].includes(status);
            const tone = status === "failed" ? "red" : ["delivered", "read"].includes(status) ? "emerald" : "slate";
            return <div className={`p-3.5 rounded-xl border leading-relaxed ${tone === "red" ? "bg-red-50 border-red-200 text-red-900" : tone === "emerald" ? "bg-emerald-50 border-emerald-200 text-emerald-900" : "bg-slate-50 border-slate-200 text-slate-900"}`}>
              <strong>Notification Test ({humanizeLabel(notifTestResult.channel)}):</strong> status ={" "}
              <strong>{status === "simulated" ? "Simulated" : status === "sent" ? "Accepted by Meta" : humanizeLabel(status)}</strong> · provider ={" "}
              {humanizeLabel(notifTestResult.provider)}
              <div className="mt-1">
                Mode: {notifTestResult.is_dry_run ? "Dry-run simulation (not delivered)" : "Live provider response"}
              </div>
              {notifTestResult.error_message && (
                <div className="mt-1 text-red-700 dark:text-red-300">Error: {notifTestResult.error_message}</div>
              )}
              <div className="mt-1">
                Message preview: "{notifTestResult.message_preview}"
              </div>
              {notifTestResult.provider_message_id && !notifTestResult.is_dry_run && !terminal && <button type="button" onClick={() => refreshDeliveryStatus()} className="mt-2 underline">Refresh delivery status</button>}
              {notifTestResult.provider_message_id && !notifTestResult.is_dry_run && terminal === false && <span className="ml-3 text-sm">Waiting for Meta delivery update</span>}
            </div>;
          })()}
        </div>
      )}
    </div>
  );
};
