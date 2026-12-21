import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  ArrowRight,
  IndianRupee,
  ShoppingBag,
  TrendingDown,
  Upload,
} from "lucide-react";
import { getChartColors } from "../components/ChartTheme";
import { formatINR } from "../components/RiskBadge";
import { ChartSkeleton, KpiCardSkeleton, Skeleton } from "../components/Skeleton";
import { useTheme } from "../hooks/useTheme";
import { apiClient, extractApiError } from "../services/api";

const RISK_BAR_COLORS: Record<string, string> = {
  LOW: "#10b981",
  MEDIUM: "#f59e0b",
  HIGH: "#ef4444",
};

export const DashboardPage: React.FC = () => {
  const { isDark } = useTheme();
  const chart = getChartColors(isDark);
  const [overview, setOverview] = useState<any>(null);
  const [trends, setTrends] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [ovRes, trRes] = await Promise.all([
        apiClient.get("/analytics/overview"),
        apiClient.get("/analytics/trends?granularity=week"),
      ]);
      setOverview(ovRes.data);
      setTrends(trRes.data.series || []);
    } catch (err: any) {
      setError(extractApiError(err, "Failed to load dashboard metrics."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="space-y-2">
          <Skeleton className="h-7 w-48" />
          <Skeleton className="h-4 w-80 max-w-full" />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          <KpiCardSkeleton />
          <KpiCardSkeleton />
          <KpiCardSkeleton />
          <KpiCardSkeleton />
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2">
            <ChartSkeleton height="h-72" />
          </div>
          <ChartSkeleton height="h-72" />
        </div>
      </div>
    );
  }

  if (error || !overview) {
    return (
      <div className="ui-card p-6 text-center space-y-3">
        <p className="text-sm text-rose-600 dark:text-rose-400">
          {error || "Unable to load dashboard data."}
        </p>
        <button
          onClick={loadData}
          className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-xs font-medium"
        >
          Retry
        </button>
      </div>
    );
  }

  const riskChartData = [
    { tier: "LOW", count: Number(overview.risk_distribution?.LOW || 0) },
    { tier: "MEDIUM", count: Number(overview.risk_distribution?.MEDIUM || 0) },
    { tier: "HIGH", count: Number(overview.risk_distribution?.HIGH || 0) },
  ];
  const totalScored = riskChartData.reduce((acc, d) => acc + d.count, 0);

  const rawNetSavings = Number(overview.financials?.estimated_net_savings || 0);
  const interventionCost = Number(overview.financials?.total_intervention_cost || 0);
  const avoidedLoss = Number(overview.financials?.estimated_avoided_rto_cost || 0);
  const isNetPositive = rawNetSavings >= 0;

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Seller Overview
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-0.5">
            Historical RTO performance, risk distribution, and financial impact
          </p>
        </div>
        <Link
          to="/imports"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium shadow-sm shadow-indigo-600/20 transition-colors"
        >
          <Upload className="w-4 h-4" />
          Import Orders CSV
        </Link>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {/* Total Orders */}
        <div className="ui-card relative overflow-hidden p-5 border-t-[3px] border-t-indigo-500">
          <div className="flex items-start justify-between gap-3">
            <div className="space-y-1">
              <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Total Orders
              </div>
              <div className="text-3xl font-bold tracking-tight tabular-nums text-slate-900 dark:text-white">
                {Number(overview.total_orders || 0).toLocaleString("en-IN")}
              </div>
            </div>
            <div className="w-10 h-10 rounded-xl bg-indigo-50 dark:bg-indigo-500/15 text-indigo-600 dark:text-indigo-400 flex items-center justify-center shrink-0">
              <ShoppingBag className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800/80 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400 tabular-nums">
            <span>Eligible: {overview.eligible_orders}</span>
            <span>Pending: {overview.pending_orders}</span>
          </div>
        </div>

        {/* Historical RTO Rate */}
        <div className="ui-card relative overflow-hidden p-5 border-t-[3px] border-t-rose-500">
          <div className="flex items-start justify-between gap-3">
            <div className="space-y-1">
              <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Historical RTO Rate
              </div>
              <div className="text-3xl font-bold tracking-tight tabular-nums text-rose-600 dark:text-rose-400">
                {overview.overall_rto_rate}%
              </div>
            </div>
            <div className="w-10 h-10 rounded-xl bg-rose-50 dark:bg-rose-500/15 text-rose-600 dark:text-rose-400 flex items-center justify-center shrink-0">
              <TrendingDown className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800/80 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400 tabular-nums">
            <span>RTO: {overview.rto_orders}</span>
            <span>Delivered: {overview.delivered_orders}</span>
          </div>
        </div>

        {/* High-Risk Flagged */}
        <div className="ui-card relative overflow-hidden p-5 border-t-[3px] border-t-amber-500">
          <div className="flex items-start justify-between gap-3">
            <div className="space-y-1">
              <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
                High-Risk Flagged Orders
              </div>
              <div className="text-3xl font-bold tracking-tight tabular-nums text-amber-600 dark:text-amber-400">
                {Number(overview.high_risk_orders || 0).toLocaleString("en-IN")}
              </div>
            </div>
            <div className="w-10 h-10 rounded-xl bg-amber-50 dark:bg-amber-500/15 text-amber-600 dark:text-amber-400 flex items-center justify-center shrink-0">
              <AlertTriangle className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800/80 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400 tabular-nums">
            <span>
              Pending approvals:{" "}
              {overview.interventions_summary?.pending_approval || 0}
            </span>
            <Link
              to="/interventions"
              className="text-indigo-600 dark:text-indigo-400 hover:underline font-medium"
            >
              Review
            </Link>
          </div>
        </div>

        {/* Financial Impact */}
        <div className="ui-card relative overflow-hidden p-5 border-t-[3px] border-t-emerald-500">
          <div className="flex items-start justify-between gap-3">
            <div className="space-y-1">
              <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Est. RTO Losses
              </div>
              <div className="text-2xl sm:text-3xl font-bold tracking-tight tabular-nums text-slate-900 dark:text-white">
                {formatINR(overview.financials?.estimated_total_rto_loss)}
              </div>
            </div>
            <div className="w-10 h-10 rounded-xl bg-emerald-50 dark:bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 flex items-center justify-center shrink-0">
              <IndianRupee className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800/80 flex items-center justify-between text-xs tabular-nums gap-2">
            {isNetPositive ? (
              <span className="text-emerald-600 dark:text-emerald-400 font-medium">
                Net savings: {formatINR(rawNetSavings)}
              </span>
            ) : (
              <span className="text-slate-600 dark:text-slate-400">
                Saved: <strong className="text-emerald-600 dark:text-emerald-400">{formatINR(avoidedLoss)}</strong>
              </span>
            )}
            <span className="text-slate-500 dark:text-slate-400">
              Cost: {formatINR(interventionCost)}
            </span>
          </div>
        </div>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Weekly Historical RTO Trend (AreaChart) */}
        <div className="lg:col-span-2 ui-card p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                Weekly Historical RTO Rate Trend (%)
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                Confirmed return-to-origin percentage across eligible shipments
              </p>
            </div>
            <Link
              to="/analytics"
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:underline whitespace-nowrap"
            >
              Deep dive <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          {trends.length === 0 ? (
            <div className="h-64 flex flex-col items-center justify-center text-center gap-2 rounded-xl border border-dashed border-slate-200 dark:border-slate-800 p-6">
              <p className="text-sm text-slate-500 dark:text-slate-400">
                No eligible historical orders yet.
              </p>
              <Link
                to="/imports"
                className="text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:underline"
              >
                Upload a CSV to populate trend analytics
              </Link>
            </div>
          ) : (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart
                  data={trends}
                  margin={{ top: 8, right: 12, left: -12, bottom: 0 }}
                >
                  <defs>
                    <linearGradient id="rtoRateFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#ef4444" stopOpacity={0.28} />
                      <stop offset="95%" stopColor="#ef4444" stopOpacity={0.01} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid
                    strokeDasharray="3 3"
                    stroke={chart.grid}
                    vertical={false}
                  />
                  <XAxis
                    dataKey="period"
                    tick={{ fontSize: 11, fill: chart.axis }}
                    tickLine={false}
                    axisLine={{ stroke: chart.grid }}
                  />
                  <YAxis
                    unit="%"
                    tick={{ fontSize: 11, fill: chart.axis }}
                    tickLine={false}
                    axisLine={false}
                  />
                  <Tooltip
                    contentStyle={chart.tooltipStyle}
                    labelStyle={chart.tooltipLabelStyle}
                    itemStyle={chart.tooltipItemStyle}
                    formatter={(val: any) => [`${val}%`, "RTO Rate"]}
                  />
                  <Area
                    type="monotone"
                    dataKey="rto_rate"
                    name="RTO Rate %"
                    stroke="#ef4444"
                    strokeWidth={2.5}
                    fill="url(#rtoRateFill)"
                    activeDot={{ r: 5, strokeWidth: 2, fill: "#ef4444" }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Risk Distribution BarChart */}
        <div className="ui-card p-5 flex flex-col">
          <div className="mb-4">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
              Scored Order Risk Distribution
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 tabular-nums">
              {totalScored.toLocaleString("en-IN")} scored order
              {totalScored === 1 ? "" : "s"} across 3 tiers
            </p>
          </div>

          <div className="h-64 flex-1">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={riskChartData}
                margin={{ top: 8, right: 8, left: -16, bottom: 0 }}
              >
                <CartesianGrid
                  strokeDasharray="3 3"
                  stroke={chart.grid}
                  vertical={false}
                />
                <XAxis
                  dataKey="tier"
                  tick={{ fontSize: 11, fontWeight: 600, fill: chart.axis }}
                  tickLine={false}
                  axisLine={{ stroke: chart.grid }}
                />
                <YAxis
                  allowDecimals={false}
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
                <Bar dataKey="count" name="Orders" radius={[8, 8, 0, 0]} maxBarSize={56}>
                  {riskChartData.map((entry) => (
                    <Cell
                      key={entry.tier}
                      fill={RISK_BAR_COLORS[entry.tier] || "#6366f1"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          {totalScored < 10 && (
            <div className="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between gap-2 text-xs">
              <span className="text-slate-500 dark:text-slate-400">
                Few orders scored so far.
              </span>
              <Link
                to="/orders"
                className="font-medium text-indigo-600 dark:text-indigo-400 hover:underline whitespace-nowrap"
              >
                Score orders →
              </Link>
            </div>
          )}
        </div>
      </div>

      {/* Financial Assumptions Footer Card */}
      <div className="ui-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-sm font-semibold text-slate-900 dark:text-white">
            Financial Calculation Assumptions
          </div>
          <span className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold tabular-nums bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 border border-slate-200 dark:border-slate-700">
            Per-RTO Direct Cost: {formatINR(overview.financials?.per_rto_direct_cost)}
          </span>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 text-xs">
          {[
            {
              label: "Forward Shipping",
              value: overview.financials?.cost_assumptions?.forward_shipping_cost,
            },
            {
              label: "Reverse Shipping",
              value: overview.financials?.cost_assumptions?.reverse_shipping_cost,
            },
            {
              label: "Packaging",
              value: overview.financials?.cost_assumptions?.packaging_cost,
            },
            {
              label: "Handling",
              value: overview.financials?.cost_assumptions?.operational_handling_cost,
            },
            {
              label: "Total Intervention Cost",
              value: overview.financials?.total_intervention_cost,
            },
          ].map((item) => (
            <div
              key={item.label}
              className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200/70 dark:border-slate-800"
            >
              <div className="text-slate-500 dark:text-slate-400">{item.label}</div>
              <div className="text-sm font-semibold tabular-nums text-slate-900 dark:text-white mt-0.5">
                {formatINR(item.value)}
              </div>
            </div>
          ))}
        </div>
        {overview.financials?.methodology_note && (
          <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
            {overview.financials.methodology_note}
          </p>
        )}
      </div>
    </div>
  );
};
