import React, { useEffect, useState } from "react";
import { ChevronRight, Sparkles, X } from "lucide-react";
import { RiskBadge } from "../components/RiskBadge";
import { TableSkeleton } from "../components/Skeleton";
import { StatusBadge } from "../components/StatusBadge";
import { apiClient } from "../services/api";
import type { PredictionSummary } from "../types/api";

function cleanExplanation(text?: string | null): string {
  if (!text) return "No explanation summary available.";
  return text.replace(/^\s*\[DEMO MODEL\s*[-–—]\s*Synthetic Data\]\s*/i, "").trim();
}

function formatCompactModelVersion(version?: string | null): string {
  if (!version) return "—";
  const match = version.match(/v\d+(?:\.\d+)?/i);
  if (match) return match[0];
  return version.length > 12 ? `${version.slice(0, 12)}…` : version;
}

export const PredictionsPage: React.FC = () => {
  const [items, setItems] = useState<PredictionSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [riskFilter, setRiskFilter] = useState("");
  const [selected, setSelected] = useState<PredictionSummary | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const params: Record<string, any> = {};
      if (riskFilter) params.risk_category = riskFilter;
      const res = await apiClient.get<PredictionSummary[]>("/predictions", {
        params,
      });
      setItems(res.data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [riskFilter]);

  useEffect(() => {
    if (!selected) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSelected(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selected]);

  const maxImpact = selected?.feature_contributions?.length
    ? Math.max(
        0.05,
        ...selected.feature_contributions.map((f) =>
          Math.abs(f.impact_on_probability)
        )
      )
    : 0.1;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Prediction History
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-0.5">
            Append-only audit log of calibrated ML risk scores, model versions, and explanations
          </p>
        </div>
        <select
          value={riskFilter}
          onChange={(e) => setRiskFilter(e.target.value)}
          className="ui-input px-3 py-2 text-sm"
        >
          <option value="">All Risk Tiers</option>
          <option value="HIGH">High</option>
          <option value="MEDIUM">Medium</option>
          <option value="LOW">Low</option>
        </select>
      </div>

      {loading ? (
        <TableSkeleton rows={7} cols={7} />
      ) : (
        <div className="ui-card overflow-hidden">
          <div className="overflow-x-auto max-h-[640px]">
            <table className="w-full text-sm text-left">
              <thead className="sticky top-0 z-10">
                <tr>
                  <th className="ui-th">Order</th>
                  <th className="ui-th">Risk</th>
                  <th className="ui-th">Probability</th>
                  <th className="ui-th">Suggested Action</th>
                  <th className="ui-th">Pincode Source</th>
                  <th className="ui-th">Model</th>
                  <th className="ui-th">Explanation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {items.map((p) => {
                  const isSelected = selected?.id === p.id;
                  const summary = cleanExplanation(p.explanation_summary);
                  const compactVersion = formatCompactModelVersion(p.model_version);

                  return (
                    <tr
                      key={p.id}
                      onClick={() => setSelected(p)}
                      className={`h-14 cursor-pointer transition-colors ${
                        isSelected
                          ? "bg-indigo-50/70 dark:bg-indigo-500/10"
                          : "hover:bg-slate-50 dark:hover:bg-slate-800/40"
                      }`}
                    >
                      <td className="px-3.5 py-2.5 font-semibold text-slate-900 dark:text-slate-100 whitespace-nowrap">
                        {p.external_order_id || `#${p.order_id}`}
                      </td>
                      <td className="px-3.5 py-2.5 whitespace-nowrap">
                        <RiskBadge category={p.risk_category} />
                      </td>
                      <td className="px-3.5 py-2.5 whitespace-nowrap">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold tabular-nums text-slate-900 dark:text-slate-100 w-11">
                            {p.risk_percentage}%
                          </span>
                          <div className="w-16 h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden hidden sm:block">
                            <div
                              className={`h-full rounded-full ${
                                p.risk_category === "HIGH"
                                  ? "bg-rose-500"
                                  : p.risk_category === "MEDIUM"
                                  ? "bg-amber-500"
                                  : "bg-emerald-500"
                              }`}
                              style={{
                                width: `${Math.min(100, Math.max(4, p.risk_percentage))}%`,
                              }}
                            />
                          </div>
                        </div>
                      </td>
                      <td className="px-3.5 py-2.5 whitespace-nowrap">
                        <StatusBadge status={p.suggested_action} />
                      </td>
                      <td className="px-3.5 py-2.5 whitespace-nowrap">
                        <StatusBadge status={p.pincode_data_source} />
                      </td>
                      <td className="px-3.5 py-2.5 whitespace-nowrap">
                        <span
                          title={p.model_version}
                          className="inline-flex items-center px-2 py-0.5 rounded-md font-mono text-[11px] font-medium bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700"
                        >
                          {compactVersion}
                        </span>
                      </td>
                      <td className="px-3.5 py-2.5 whitespace-nowrap">
                        <div className="flex items-center justify-between gap-3 max-w-xs">
                          <span
                            title={summary}
                            className="text-xs text-slate-500 dark:text-slate-400 line-clamp-1 truncate min-w-0 flex-1 hidden xl:block"
                          >
                            {summary}
                          </span>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelected(p);
                            }}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold text-indigo-600 dark:text-indigo-400 bg-indigo-50/80 dark:bg-indigo-500/10 hover:bg-indigo-100 dark:hover:bg-indigo-500/20 border border-indigo-200/70 dark:border-indigo-500/30 transition-colors shrink-0"
                          >
                            <Sparkles className="w-3 h-3" />
                            <span>View Details</span>
                            <ChevronRight className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
                {items.length === 0 && (
                  <tr>
                    <td
                      colSpan={7}
                      className="px-6 py-10 text-center text-sm text-slate-500 dark:text-slate-400"
                    >
                      No predictions recorded yet. Train a model and score an order.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Risk Explanation Slide-Over Drawer */}
      {selected && (
        <div
          className="fixed inset-0 z-50 flex justify-end"
          role="dialog"
          aria-modal="true"
          aria-label="Prediction Risk Explanation"
        >
          <div
            className="fixed inset-0 bg-slate-950/50 backdrop-blur-[2px] animate-backdrop-in"
            onClick={() => setSelected(null)}
          />
          <div className="relative animate-drawer-in w-full max-w-lg bg-white dark:bg-[#0f172a] border-l border-slate-200 dark:border-slate-800 shadow-2xl h-full flex flex-col z-10">
            {/* Drawer Header */}
            <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-start justify-between gap-3 shrink-0">
              <div className="space-y-1">
                <div className="flex items-center gap-2.5 flex-wrap">
                  <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                    {selected.external_order_id || `#${selected.order_id}`}
                  </h2>
                  <RiskBadge category={selected.risk_category} />
                </div>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Prediction Risk Explanation &amp; Contributing Signals
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelected(null)}
                aria-label="Close details drawer"
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Drawer Body */}
            <div className="flex-1 overflow-y-auto p-6 space-y-6">
              {/* Calibrated Probability Card */}
              <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-900/90 border border-slate-200/80 dark:border-slate-800 space-y-3">
                <div className="flex items-end justify-between gap-2">
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      Calibrated RTO Probability
                    </div>
                    <div className="text-3xl font-bold tabular-nums text-slate-900 dark:text-white mt-0.5">
                      {selected.risk_percentage}%
                    </div>
                  </div>
                  <StatusBadge status={selected.suggested_action} />
                </div>

                <div className="w-full h-3 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-500 ${
                      selected.risk_category === "HIGH"
                        ? "bg-gradient-to-r from-amber-500 to-rose-500"
                        : selected.risk_category === "MEDIUM"
                        ? "bg-gradient-to-r from-emerald-500 to-amber-500"
                        : "bg-emerald-500"
                    }`}
                    style={{
                      width: `${Math.min(
                        100,
                        Math.max(2, Number(selected.risk_percentage || 0))
                      )}%`,
                    }}
                  />
                </div>

                <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
                  <span>0% (Low Risk)</span>
                  <span>100% (High Risk)</span>
                </div>
              </div>

              {/* Metadata Grid */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200/70 dark:border-slate-800">
                  <div className="text-slate-500 dark:text-slate-400 mb-1.5">
                    Suggested Action
                  </div>
                  <StatusBadge status={selected.suggested_action} />
                </div>

                <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200/70 dark:border-slate-800">
                  <div className="text-slate-500 dark:text-slate-400 mb-1.5">
                    Pincode Source
                  </div>
                  <StatusBadge status={selected.pincode_data_source} />
                </div>

                <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200/70 dark:border-slate-800 sm:col-span-2 flex flex-wrap items-center justify-between gap-2">
                  <span className="text-slate-500 dark:text-slate-400">
                    Model Version
                  </span>
                  <span
                    title={selected.model_version}
                    className="font-mono text-[11px] px-2 py-0.5 rounded-md bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 break-all"
                  >
                    {selected.model_version}
                  </span>
                </div>
              </div>

              {/* Explanation Summary Card */}
              <div className="space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Explanation Summary
                </h3>
                <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-900/70 border border-slate-200/80 dark:border-slate-800 text-sm text-slate-700 dark:text-slate-200 leading-relaxed">
                  {cleanExplanation(selected.explanation_summary)}
                </div>
              </div>

              {/* Top Risk Factors */}
              {selected.feature_contributions &&
                selected.feature_contributions.length > 0 && (
                  <div className="space-y-3">
                    <div className="flex items-center justify-between">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                        Top Risk Factors
                      </h3>
                      <div className="flex items-center gap-3 text-[11px] text-slate-500 dark:text-slate-400">
                        <span className="inline-flex items-center gap-1">
                          <span className="w-2 h-2 rounded-full bg-rose-500" />
                          Raises risk
                        </span>
                        <span className="inline-flex items-center gap-1">
                          <span className="w-2 h-2 rounded-full bg-emerald-500" />
                          Lowers risk
                        </span>
                      </div>
                    </div>

                    <div className="space-y-2.5">
                      {selected.feature_contributions.map((fc) => {
                        const pct = fc.impact_on_probability * 100;
                        const isPositive = fc.impact_on_probability > 0;
                        const widthPct = Math.min(
                          100,
                          Math.max(
                            4,
                            (Math.abs(fc.impact_on_probability) / maxImpact) * 100
                          )
                        );
                        return (
                          <div
                            key={fc.feature}
                            className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200/70 dark:border-slate-800 space-y-1.5"
                          >
                            <div className="flex items-center justify-between gap-2 text-xs">
                              <span className="font-medium text-slate-800 dark:text-slate-100">
                                {fc.label}
                              </span>
                              <span
                                className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold tabular-nums border ${
                                  isPositive
                                    ? "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30"
                                    : "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30"
                                }`}
                              >
                                {pct >= 0 ? "+" : ""}
                                {pct.toFixed(1)}%
                              </span>
                            </div>
                            <div className="w-full h-2 rounded-full bg-slate-200/80 dark:bg-slate-800 overflow-hidden">
                              <div
                                className={`h-full rounded-full ${
                                  isPositive ? "bg-rose-500" : "bg-emerald-500"
                                }`}
                                style={{ width: `${widthPct}%` }}
                              />
                            </div>
                            <div className="text-[11px] text-slate-500 dark:text-slate-400">
                              Observed value:{" "}
                              <strong className="text-slate-700 dark:text-slate-300">
                                {String(fc.value)}
                              </strong>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
            </div>

            {/* Drawer Footer */}
            <div className="px-6 py-3.5 border-t border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/70 flex justify-end shrink-0">
              <button
                type="button"
                onClick={() => setSelected(null)}
                className="px-4 py-2 rounded-lg text-xs font-semibold border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-white dark:hover:bg-slate-800 transition-colors"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
