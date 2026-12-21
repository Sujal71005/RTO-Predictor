import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { getChartColors } from "../components/ChartTheme";
import { formatINR } from "../components/RiskBadge";
import { ChartSkeleton, Skeleton, TableSkeleton } from "../components/Skeleton";
import { PaymentBadge } from "../components/StatusBadge";
import { SlidingSegmentedControl } from "../components/ui/SlidingSegmentedControl";
import { useTheme } from "../hooks/useTheme";
import { apiClient } from "../services/api";

export const AnalyticsPage: React.FC = () => {
  const { isDark } = useTheme();
  const chart = getChartColors(isDark);
  const [overview, setOverview] = useState<any>(null);
  const [trends, setTrends] = useState<any[]>([]);
  const [detailed, setDetailed] = useState<any>(null);
  const [holdout, setHoldout] = useState<any>(null);
  const [controlPct, setControlPct] = useState<number>(15);
  const [granularity, setGranularity] = useState<"week" | "month">("week");

  useEffect(() => {
    Promise.all([
      apiClient.get("/analytics/overview"),
      apiClient.get(`/analytics/trends?granularity=${granularity}`),
      apiClient.get("/analytics/detailed"),
      apiClient.get(`/analytics/holdout-experiment?control_pct=${controlPct}`),
    ]).then(([ov, tr, det, ho]) => {
      setOverview(ov.data);
      setTrends(tr.data.series || []);
      setDetailed(det.data);
      setHoldout(ho.data);
    });
  }, [granularity, controlPct]);

  if (!overview || !detailed) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-7 w-72" />
        <ChartSkeleton height="h-72" />
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <TableSkeleton rows={3} cols={5} />
          <TableSkeleton rows={4} cols={4} />
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            RTO Analytics &amp; Cost Savings
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-0.5">
            Delivered vs RTO comparison, payment methods, order value bands, and before/after analysis
          </p>
        </div>
        <SlidingSegmentedControl
          size="sm"
          ariaLabel="Analytics granularity"
          value={granularity}
          onChange={setGranularity}
          options={[
            { value: "week", label: "Weekly" },
            { value: "month", label: "Monthly" },
          ]}
        />
      </div>

      {/* Main Volume Chart */}
      <div className="ui-card p-5">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">
          Delivered vs Confirmed RTO Volume Over Time
        </h2>
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={trends} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={chart.grid} vertical={false} />
              <XAxis
                dataKey="period"
                tick={{ fontSize: 11, fill: chart.axis }}
                tickLine={false}
                axisLine={{ stroke: chart.grid }}
              />
              <YAxis
                tick={{ fontSize: 11, fill: chart.axis }}
                tickLine={false}
                axisLine={false}
              />
              <Tooltip
                cursor={{ fill: isDark ? "rgba(148,163,184,0.08)" : "rgba(148,163,184,0.12)" }}
                contentStyle={chart.tooltipStyle}
                labelStyle={chart.tooltipLabelStyle}
                itemStyle={chart.tooltipItemStyle}
              />
              <Legend wrapperStyle={{ fontSize: "12px", color: chart.legendColor }} />
              <Bar dataKey="delivered" name="Delivered" fill="#10b981" radius={[6, 6, 0, 0]} />
              <Bar dataKey="rto" name="Confirmed RTO" fill="#ef4444" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Comparison Tables */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="ui-card overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
              COD vs Prepaid Comparison
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead>
                <tr>
                  <th className="ui-th">Payment</th>
                  <th className="ui-th">Eligible</th>
                  <th className="ui-th">Delivered</th>
                  <th className="ui-th">RTO</th>
                  <th className="ui-th">RTO Rate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {(detailed.payment_comparison || []).map((row: any) => (
                  <tr
                    key={row.payment_method}
                    className="hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors"
                  >
                    <td className="px-3.5 py-3">
                      <PaymentBadge method={row.payment_method} />
                    </td>
                    <td className="px-3.5 py-3 tabular-nums">{row.eligible_orders}</td>
                    <td className="px-3.5 py-3 tabular-nums text-emerald-600 dark:text-emerald-400">
                      {row.delivered}
                    </td>
                    <td className="px-3.5 py-3 tabular-nums text-rose-600 dark:text-rose-400">
                      {row.rto}
                    </td>
                    <td className="px-3.5 py-3 tabular-nums font-semibold">
                      {row.rto_rate}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="ui-card overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
              Order Value Band RTO Analysis
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead>
                <tr>
                  <th className="ui-th">Value Band</th>
                  <th className="ui-th">Eligible</th>
                  <th className="ui-th">RTO</th>
                  <th className="ui-th">RTO Rate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {(detailed.value_band_analysis || []).map((row: any) => (
                  <tr
                    key={row.band}
                    className="hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors"
                  >
                    <td className="px-3.5 py-3 font-medium">{row.band}</td>
                    <td className="px-3.5 py-3 tabular-nums">{row.eligible_orders}</td>
                    <td className="px-3.5 py-3 tabular-nums text-rose-600 dark:text-rose-400">
                      {row.rto}
                    </td>
                    <td className="px-3.5 py-3 tabular-nums font-semibold">
                      {row.rto_rate}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Before / After & Net Savings */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="ui-card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
            Before / After Period Comparison (Observational)
          </h2>
          {detailed.before_after?.before ? (
            <div className="grid grid-cols-2 gap-3 text-sm">
              <div className="p-4 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800">
                <div className="text-xs text-slate-500 dark:text-slate-400">
                  Before Midpoint
                </div>
                <div className="text-2xl font-bold tabular-nums text-slate-900 dark:text-white mt-1">
                  {detailed.before_after.before.rto_rate}%
                </div>
                <div className="text-xs text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
                  {detailed.before_after.before.rto} RTO /{" "}
                  {detailed.before_after.before.eligible_orders} eligible
                </div>
              </div>
              <div className="p-4 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800">
                <div className="text-xs text-slate-500 dark:text-slate-400">
                  After Midpoint
                </div>
                <div className="text-2xl font-bold tabular-nums text-slate-900 dark:text-white mt-1">
                  {detailed.before_after.after.rto_rate}%
                </div>
                <div className="text-xs text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
                  {detailed.before_after.after.rto} RTO /{" "}
                  {detailed.before_after.after.eligible_orders} eligible
                </div>
              </div>
            </div>
          ) : (
            <div className="text-xs text-slate-500 dark:text-slate-400 py-4">
              At least 10 eligible orders required.
            </div>
          )}
          <p className="text-xs text-slate-500 dark:text-slate-400 italic leading-relaxed">
            {detailed.before_after?.observational_disclaimer}
          </p>
        </div>

        <div className="ui-card p-5 space-y-3 text-sm">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
            Estimated Net Savings Breakdown
          </h2>
          <div className="space-y-2.5">
            <div className="flex justify-between gap-3">
              <span className="text-slate-600 dark:text-slate-400">
                Estimated Total Historical RTO Loss
              </span>
              <strong className="tabular-nums text-rose-600 dark:text-rose-400">
                {formatINR(overview.financials?.estimated_total_rto_loss)}
              </strong>
            </div>
            <div className="flex justify-between gap-3">
              <span className="text-slate-600 dark:text-slate-400">
                Estimated Avoided RTO Cost (
                {overview.financials?.avoided_rto_candidates} candidates)
              </span>
              <strong className="tabular-nums text-emerald-600 dark:text-emerald-400">
                {formatINR(overview.financials?.estimated_avoided_rto_cost)}
              </strong>
            </div>
            <div className="flex justify-between gap-3">
              <span className="text-slate-600 dark:text-slate-400">
                Total Executed Intervention Cost
              </span>
              <strong className="tabular-nums text-slate-900 dark:text-slate-100">
                {formatINR(overview.financials?.total_intervention_cost)}
              </strong>
            </div>
            <div className="flex justify-between gap-3 pt-3 border-t border-slate-200 dark:border-slate-800 font-bold">
              <span className="text-slate-900 dark:text-white">
                Estimated Net Savings
              </span>
              <span className="tabular-nums text-indigo-600 dark:text-indigo-400">
                {formatINR(overview.financials?.estimated_net_savings)}
              </span>
            </div>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 italic pt-1 leading-relaxed">
            {overview.financials?.methodology_note}
          </p>
        </div>
      </div>

      {/* Holdout Experiment */}
      {holdout && (
        <div className="ui-card p-5 space-y-4 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                Randomized Holdout / A/B Uplift Evaluation
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                Deterministic SHA-256 cohort split ({100 - holdout.control_pct}% Treatment vs.{" "}
                {holdout.control_pct}% Control) • Scope: {holdout.evaluation_scope}
              </p>
            </div>
            <label className="text-xs text-slate-600 dark:text-slate-400 flex items-center gap-2">
              Control %:
              <select
                value={controlPct}
                onChange={(e) => setControlPct(Number(e.target.value))}
                className="ui-input px-2.5 py-1.5 text-xs"
              >
                <option value={10}>10%</option>
                <option value={15}>15%</option>
                <option value={20}>20%</option>
                <option value={25}>25%</option>
              </select>
            </label>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            <div className="p-3.5 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800">
              <div className="text-slate-500 dark:text-slate-400">
                Treatment RTO Rate
              </div>
              <div className="text-xl font-bold tabular-nums text-slate-900 dark:text-white mt-1">
                {holdout.treatment.rto_rate}%
              </div>
              <div className="text-slate-500 dark:text-slate-400 mt-0.5 tabular-nums">
                {holdout.treatment.rto} / {holdout.treatment.eligible_orders} eligible
              </div>
            </div>
            <div className="p-3.5 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800">
              <div className="text-slate-500 dark:text-slate-400">
                Holdout Control RTO Rate
              </div>
              <div className="text-xl font-bold tabular-nums text-slate-900 dark:text-white mt-1">
                {holdout.control.rto_rate}%
              </div>
              <div className="text-slate-500 dark:text-slate-400 mt-0.5 tabular-nums">
                {holdout.control.rto} / {holdout.control.eligible_orders} eligible
              </div>
            </div>
            <div className="p-3.5 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800">
              <div className="text-slate-500 dark:text-slate-400">
                Observed Lift / p-value
              </div>
              <div className="text-xl font-bold tabular-nums text-indigo-600 dark:text-indigo-400 mt-1">
                {holdout.absolute_rto_reduction_pp > 0 ? "+" : ""}
                {holdout.absolute_rto_reduction_pp} pp
              </div>
              <div className="text-slate-500 dark:text-slate-400 mt-0.5 tabular-nums">
                p = {holdout.p_value !== null ? holdout.p_value : "n/a"} | z ={" "}
                {holdout.z_score !== null ? holdout.z_score : "n/a"}
              </div>
            </div>
            <div className="p-3.5 bg-slate-50 dark:bg-slate-900/70 rounded-xl border border-slate-200/80 dark:border-slate-800">
              <div className="text-slate-500 dark:text-slate-400">
                Est. Causal Gross Savings
              </div>
              <div className="text-xl font-bold tabular-nums text-emerald-600 dark:text-emerald-400 mt-1">
                {formatINR(holdout.estimated_causal_gross_savings)}
              </div>
              <div className="text-slate-500 dark:text-slate-400 mt-0.5 tabular-nums">
                {holdout.estimated_rtos_prevented_in_treatment} RTOs @{" "}
                {formatINR(holdout.per_rto_direct_cost)}
              </div>
            </div>
          </div>
          <div
            className={`p-3 rounded-lg border text-xs leading-relaxed ${
              holdout.statistically_significant_95pct
                ? "bg-emerald-50 dark:bg-emerald-500/10 border-emerald-200 dark:border-emerald-500/30 text-emerald-900 dark:text-emerald-200"
                : "bg-amber-50 dark:bg-amber-500/10 border-amber-200 dark:border-amber-500/30 text-amber-900 dark:text-amber-200"
            }`}
          >
            <strong>Statistical Verdict:</strong> {holdout.verdict}
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 italic leading-relaxed">
            {holdout.disclaimer}
          </p>
        </div>
      )}
    </div>
  );
};
