import React, { useEffect, useState } from "react";
import { RiskBadge } from "../components/RiskBadge";
import { TableSkeleton } from "../components/Skeleton";
import { StatusBadge } from "../components/StatusBadge";
import { apiClient } from "../services/api";
import type { PredictionSummary } from "../types/api";

export const PredictionsPage: React.FC = () => {
  const [items, setItems] = useState<PredictionSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [riskFilter, setRiskFilter] = useState("");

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
                  <th className="ui-th">Model Version</th>
                  <th className="ui-th">Explanation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {items.map((p) => (
                  <tr
                    key={p.id}
                    className="align-top hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors"
                  >
                    <td className="px-3.5 py-3 font-semibold text-slate-900 dark:text-slate-100 whitespace-nowrap">
                      {p.external_order_id || `#${p.order_id}`}
                    </td>
                    <td className="px-3.5 py-3">
                      <RiskBadge category={p.risk_category} />
                    </td>
                    <td className="px-3.5 py-3 whitespace-nowrap">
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
                    <td className="px-3.5 py-3">
                      <StatusBadge status={p.suggested_action} />
                    </td>
                    <td className="px-3.5 py-3">
                      <StatusBadge status={p.pincode_data_source} />
                    </td>
                    <td className="px-3.5 py-3 text-xs font-mono text-slate-600 dark:text-slate-300 whitespace-nowrap">
                      {p.model_version}
                    </td>
                    <td className="px-3.5 py-3 text-xs text-slate-600 dark:text-slate-300 max-w-md leading-relaxed">
                      {p.explanation_summary}
                    </td>
                  </tr>
                ))}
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
    </div>
  );
};
