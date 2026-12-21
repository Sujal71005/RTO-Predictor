import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { getChartColors } from "../components/ChartTheme";
import { formatINR } from "../components/RiskBadge";
import { ChartSkeleton, TableSkeleton } from "../components/Skeleton";
import { ExpandableSearch } from "../components/ui/ExpandableSearch";
import { useTheme } from "../hooks/useTheme";
import { apiClient } from "../services/api";

export const ProductsPage: React.FC = () => {
  const { isDark } = useTheme();
  const chart = getChartColors(isDark);
  const [categories, setCategories] = useState<any[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiClient
      .get("/analytics/products")
      .then((res) => setCategories(res.data.categories || []))
      .finally(() => setLoading(false));
  }, []);

  const filteredCategories = search.trim()
    ? categories.filter((c) =>
        String(c.product_category || "")
          .toLowerCase()
          .includes(search.trim().toLowerCase())
      )
    : categories;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Product Category Analytics
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-0.5">
            Historical order volume, COD share, and confirmed RTO rate by product category
          </p>
        </div>
        <ExpandableSearch
          value={search}
          onChange={setSearch}
          placeholder="Search product category..."
          ariaLabel="Search product categories"
        />
      </div>

      {loading ? (
        <>
          <ChartSkeleton height="h-72" />
          <TableSkeleton rows={5} cols={7} />
        </>
      ) : (
        <>
          <div className="ui-card p-5">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">
              Historical RTO Rate (%) by Category
            </h2>
            {filteredCategories.length === 0 ? (
              <div className="h-64 flex items-center justify-center text-sm text-slate-500 dark:text-slate-400">
                {categories.length === 0 ? "No category data yet." : "No categories match your search."}
              </div>
            ) : (
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={filteredCategories}
                    margin={{ top: 8, right: 12, left: -12, bottom: 0 }}
                  >
                    <CartesianGrid
                      strokeDasharray="3 3"
                      stroke={chart.grid}
                      vertical={false}
                    />
                    <XAxis
                      dataKey="product_category"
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
                      cursor={{
                        fill: isDark
                          ? "rgba(148,163,184,0.08)"
                          : "rgba(148,163,184,0.12)",
                      }}
                      contentStyle={chart.tooltipStyle}
                      labelStyle={chart.tooltipLabelStyle}
                      itemStyle={chart.tooltipItemStyle}
                      formatter={(val: any) => [`${val}%`, "RTO Rate"]}
                    />
                    <Bar
                      dataKey="rto_rate"
                      name="RTO Rate %"
                      fill="#ef4444"
                      radius={[8, 8, 0, 0]}
                      maxBarSize={56}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="ui-card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead>
                  <tr>
                    <th className="ui-th">Category</th>
                    <th className="ui-th">Eligible Orders</th>
                    <th className="ui-th">Delivered</th>
                    <th className="ui-th">Confirmed RTO</th>
                    <th className="ui-th">RTO Rate</th>
                    <th className="ui-th">COD Share</th>
                    <th className="ui-th">Avg Order Value</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                  {filteredCategories.map((c) => (
                    <tr
                      key={c.product_category}
                      className="hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors"
                    >
                      <td className="px-3.5 py-3 font-semibold text-slate-900 dark:text-slate-100">
                        {c.product_category}
                      </td>
                      <td className="px-3.5 py-3 tabular-nums">
                        {c.eligible_orders}
                      </td>
                      <td className="px-3.5 py-3 tabular-nums text-emerald-600 dark:text-emerald-400">
                        {c.delivered_orders}
                      </td>
                      <td className="px-3.5 py-3 tabular-nums text-rose-600 dark:text-rose-400">
                        {c.rto_orders}
                      </td>
                      <td
                        className={`px-3.5 py-3 tabular-nums font-semibold ${
                          c.rto_rate >= 40
                            ? "text-rose-600 dark:text-rose-400"
                            : c.rto_rate >= 25
                            ? "text-amber-600 dark:text-amber-400"
                            : "text-emerald-600 dark:text-emerald-400"
                        }`}
                      >
                        {c.rto_rate}%
                      </td>
                      <td className="px-3.5 py-3 tabular-nums">{c.cod_share}%</td>
                      <td className="px-3.5 py-3 tabular-nums">
                        {formatINR(c.avg_order_value)}
                      </td>
                    </tr>
                  ))}
                  {filteredCategories.length === 0 && (
                    <tr>
                      <td
                        colSpan={7}
                        className="px-6 py-10 text-center text-sm text-slate-500 dark:text-slate-400"
                      >
                        {categories.length === 0 ? "No category data yet." : "No categories match your search."}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
