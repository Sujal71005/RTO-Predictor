import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Eye,
  MoreVertical,
  Plus,
  RefreshCw,
  RotateCcw,
  Sparkles,
  X,
} from "lucide-react";
import { RiskBadge, formatINR } from "../components/RiskBadge";
import { TableSkeleton } from "../components/Skeleton";
import { PaymentBadge, StatusBadge, humanizeLabel } from "../components/StatusBadge";
import { useToast } from "../components/Toast";
import { ExpandableSearch } from "../components/ui/ExpandableSearch";
import { OriginAwareMenu } from "../components/ui/OriginAwareMenu";
import { SlidingSegmentedControl } from "../components/ui/SlidingSegmentedControl";
import { apiClient, extractApiError } from "../services/api";
import type { OrderItem, OrderListResponse } from "../types/api";

export const OrdersPage: React.FC = () => {
  const toast = useToast();
  const [data, setData] = useState<OrderListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [paymentFilter, setPaymentFilter] = useState("");
  const [riskFilter, setRiskFilter] = useState("");
  const [outcomeFilter, setOutcomeFilter] = useState("");
  const [selectedOrder, setSelectedOrder] = useState<OrderItem | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [scoringId, setScoringId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [newOrder, setNewOrder] = useState({
    external_order_id: `ORD-${Date.now().toString().slice(-6)}`,
    external_customer_id: "CUST-NEW-01",
    customer_phone: "",
    messaging_consent: true,
    pincode: "800001",
    order_value: "2499",
    payment_method: "COD",
    product_category: "Electronics Accessories",
  });

  const loadOrders = async () => {
    setLoading(true);
    try {
      const params: Record<string, any> = { page, page_size: 15 };
      if (search) params.search = search;
      if (paymentFilter) params.payment_method = paymentFilter;
      if (riskFilter) params.risk_category = riskFilter;
      if (outcomeFilter) params.outcome_status = outcomeFilter;
      const res = await apiClient.get<OrderListResponse>("/orders", { params });
      setData(res.data);
    } catch (err: any) {
      toast.error(extractApiError(err, "Failed to load orders."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadOrders();
  }, [page, paymentFilter, riskFilter, outcomeFilter]);

  // Close drawer on Escape key
  useEffect(() => {
    if (!selectedOrder) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSelectedOrder(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectedOrder]);

  const handleCreateOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await apiClient.post<OrderItem>("/orders", {
        ...newOrder,
        customer_phone: newOrder.customer_phone.trim() || undefined,
        messaging_consent: newOrder.messaging_consent,
        order_value: Number(newOrder.order_value),
        score_immediately: true,
      });
      setShowCreate(false);
      setSelectedOrder(res.data);
      toast.success(`Order ${res.data.external_order_id} created and scored.`);
      setNewOrder({
        ...newOrder,
        external_order_id: `ORD-${Date.now().toString().slice(-6)}`,
        customer_phone: "",
        messaging_consent: true,
      });
      await loadOrders();
    } catch (err: any) {
      const msg = extractApiError(err, "Failed to create order.");
      setError(msg);
      toast.error(msg);
    }
  };

  const handleRecalculate = async (orderId: number) => {
    setScoringId(orderId);
    try {
      await apiClient.post(`/orders/${orderId}/predict`);
      const updated = await apiClient.get<OrderItem>(`/orders/${orderId}`);
      setSelectedOrder(updated.data);
      toast.success(`Risk score updated for ${updated.data.external_order_id}.`);
      await loadOrders();
    } catch (err: any) {
      toast.error(
        extractApiError(err, "Could not score order. Ensure a model is trained.")
      );
    } finally {
      setScoringId(null);
    }
  };

  const handleOutcomeChange = async (orderId: number, outcomeStatus: string) => {
    try {
      const res = await apiClient.put<OrderItem>(`/orders/${orderId}/outcome`, {
        outcome_status: outcomeStatus,
      });
      setSelectedOrder(res.data);
      toast.success(`Outcome updated to ${humanizeLabel(outcomeStatus)}.`);
      await loadOrders();
    } catch (err: any) {
      toast.error(extractApiError(err, "Failed to update order outcome."));
    }
  };

  const pred = selectedOrder?.latest_prediction;
  const maxImpact = pred?.feature_contributions?.length
    ? Math.max(
        0.05,
        ...pred.feature_contributions.map((f) => Math.abs(f.impact_on_probability))
      )
    : 0.1;

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Orders
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-0.5">
            Search, score incoming orders in near real-time, inspect risk explanations, and record outcomes
          </p>
        </div>
        <button
          onClick={() => setShowCreate((v) => !v)}
          className="inline-flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm font-medium shadow-sm shadow-indigo-600/20 transition-colors"
        >
          {showCreate ? <X className="w-4 h-4" /> : <Plus className="w-4 h-4" />}
          {showCreate ? "Close Form" : "New Order & Score"}
        </button>
      </div>

      {/* Create Order Form */}
      {showCreate && (
        <form
          onSubmit={handleCreateOrder}
          className="ui-card p-5 grid grid-cols-1 md:grid-cols-3 gap-3.5"
        >
          <div className="md:col-span-3 text-sm font-semibold text-slate-900 dark:text-white">
            Create &amp; Score Incoming Order
          </div>
          {error && (
            <div className="md:col-span-3 p-3 bg-rose-50 dark:bg-rose-500/10 text-rose-700 dark:text-rose-300 text-xs rounded-lg border border-rose-200 dark:border-rose-500/30">
              {error}
            </div>
          )}
          <input
            required
            value={newOrder.external_order_id}
            onChange={(e) => setNewOrder({ ...newOrder, external_order_id: e.target.value })}
            placeholder="Order ID"
            className="ui-input px-3 py-2 text-sm"
          />
          <input
            required
            value={newOrder.external_customer_id}
            onChange={(e) => setNewOrder({ ...newOrder, external_customer_id: e.target.value })}
            placeholder="Customer ID"
            className="ui-input px-3 py-2 text-sm"
          />
          <input
            required
            value={newOrder.pincode}
            onChange={(e) => setNewOrder({ ...newOrder, pincode: e.target.value })}
            placeholder="6-digit Indian Pincode"
            className="ui-input px-3 py-2 text-sm"
          />
          <input
            required
            type="number"
            min="1"
            step="0.01"
            value={newOrder.order_value}
            onChange={(e) => setNewOrder({ ...newOrder, order_value: e.target.value })}
            placeholder="Order Value (INR)"
            className="ui-input px-3 py-2 text-sm"
          />
          <select
            value={newOrder.payment_method}
            onChange={(e) => setNewOrder({ ...newOrder, payment_method: e.target.value })}
            className="ui-input px-3 py-2 text-sm"
          >
            <option value="COD">COD</option>
            <option value="PREPAID">Prepaid</option>
          </select>
          <input
            required
            value={newOrder.product_category}
            onChange={(e) => setNewOrder({ ...newOrder, product_category: e.target.value })}
            placeholder="Product Category"
            className="ui-input px-3 py-2 text-sm"
          />
          <input
            type="tel"
            value={newOrder.customer_phone}
            onChange={(e) => setNewOrder({ ...newOrder, customer_phone: e.target.value })}
            placeholder="e.g. 9876543210"
            aria-label="Customer Phone (optional)"
            className="ui-input px-3 py-2 text-sm"
          />
          <label className="md:col-span-2 flex items-start gap-2.5 px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200/80 dark:border-slate-800 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={newOrder.messaging_consent}
              onChange={(e) =>
                setNewOrder({ ...newOrder, messaging_consent: e.target.checked })
              }
              className="mt-0.5 rounded border-slate-300 dark:border-slate-600 text-indigo-600 focus:ring-indigo-500"
            />
            <span className="leading-tight">
              <span className="block text-xs font-medium text-slate-800 dark:text-slate-100">
                Customer Messaging Consent
              </span>
              <span className="block text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                Required before sending WhatsApp/SMS confirmation
              </span>
            </span>
          </label>
          <div className="md:col-span-3 flex justify-end">
            <button
              type="submit"
              className="inline-flex items-center gap-2 px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg text-sm font-medium transition-colors"
            >
              <Sparkles className="w-4 h-4" />
              Create &amp; Run ML Risk Score
            </button>
          </div>
        </form>
      )}

      {/* Filters Toolbar */}
      <div className="ui-card p-3.5 flex flex-wrap gap-3 items-center justify-between">
        <div className="flex flex-wrap items-center gap-2.5 flex-1 min-w-0">
          <ExpandableSearch
            value={search}
            onChange={setSearch}
            onSubmit={() => {
              setPage(1);
              loadOrders();
            }}
            placeholder="Search order ID, customer, pincode..."
            ariaLabel="Search orders"
          />
          <SlidingSegmentedControl
            size="sm"
            ariaLabel="Filter orders by risk tier"
            value={riskFilter}
            onChange={(val) => {
              setPage(1);
              setRiskFilter(val);
            }}
            options={[
              { value: "", label: "All Risk" },
              { value: "HIGH", label: "High" },
              { value: "MEDIUM", label: "Medium" },
              { value: "LOW", label: "Low" },
            ]}
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={paymentFilter}
            onChange={(e) => {
              setPage(1);
              setPaymentFilter(e.target.value);
            }}
            className="ui-input px-3 py-2 text-xs"
          >
            <option value="">All Payments</option>
            <option value="COD">COD</option>
            <option value="PREPAID">Prepaid</option>
          </select>
          <select
            value={outcomeFilter}
            onChange={(e) => {
              setPage(1);
              setOutcomeFilter(e.target.value);
            }}
            className="ui-input px-3 py-2 text-xs"
          >
            <option value="">All Outcomes</option>
            <option value="pending">Pending</option>
            <option value="delivered">Delivered</option>
            <option value="rto">RTO</option>
            <option value="cancelled_pre_shipment">Cancelled Pre-Ship</option>
          </select>
          <button
            onClick={() => {
              setPage(1);
              loadOrders();
            }}
            className="px-3.5 py-2 bg-slate-900 dark:bg-indigo-600 hover:bg-slate-800 dark:hover:bg-indigo-700 text-white rounded-lg text-xs font-semibold transition-colors"
          >
            Apply
          </button>
        </div>
      </div>

      {/* Orders Table */}
      {loading && !data ? (
        <TableSkeleton rows={8} cols={8} />
      ) : (
        <div className="ui-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead>
                <tr>
                  <th className="ui-th">Order ID</th>
                  <th className="ui-th">Pincode</th>
                  <th className="ui-th">Value</th>
                  <th className="ui-th">Payment</th>
                  <th className="ui-th">Category</th>
                  <th className="ui-th">Risk Score</th>
                  <th className="ui-th">Outcome</th>
                  <th className="ui-th text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {(data?.items || []).map((o) => {
                  const isSelected = selectedOrder?.id === o.id;
                  return (
                    <tr
                      key={o.id}
                      onClick={() => setSelectedOrder(o)}
                      className={`cursor-pointer transition-colors ${
                        isSelected
                          ? "bg-indigo-50/70 dark:bg-indigo-500/10"
                          : "hover:bg-slate-50 dark:hover:bg-slate-800/40"
                      }`}
                    >
                      <td className="px-3.5 py-3 font-semibold text-slate-900 dark:text-slate-100 whitespace-nowrap">
                        {o.external_order_id}
                      </td>
                      <td className="px-3.5 py-3 tabular-nums text-slate-600 dark:text-slate-300">
                        {o.pincode}
                      </td>
                      <td className="px-3.5 py-3 tabular-nums font-medium text-slate-900 dark:text-slate-100">
                        {formatINR(o.order_value)}
                      </td>
                      <td className="px-3.5 py-3">
                        <PaymentBadge method={o.payment_method} />
                      </td>
                      <td className="px-3.5 py-3 text-slate-600 dark:text-slate-300 whitespace-nowrap">
                        {o.product_category}
                      </td>
                      <td className="px-3.5 py-3">
                        <div className="flex items-center gap-2">
                          <RiskBadge category={o.latest_prediction?.risk_category} />
                          {o.latest_prediction && (
                            <span className="text-xs font-semibold tabular-nums text-slate-600 dark:text-slate-300">
                              {o.latest_prediction.risk_percentage}%
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-3.5 py-3">
                        <StatusBadge status={o.outcome_status} />
                      </td>
                      <td className="px-3.5 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelectedOrder(o);
                            }}
                            className="text-indigo-600 dark:text-indigo-400 hover:underline text-xs font-semibold"
                          >
                            Inspect
                          </button>
                          <OriginAwareMenu
                            align="right"
                            widthClass="w-48"
                            trigger={(props) => (
                              <button
                                type="button"
                                {...props}
                                aria-label={`Actions for order ${o.external_order_id}`}
                                className="p-1 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                              >
                                <MoreVertical className="w-4 h-4" />
                              </button>
                            )}
                            items={[
                              {
                                id: "inspect",
                                label: "Inspect Risk Factors",
                                icon: <Eye className="w-3.5 h-3.5 text-indigo-500" />,
                                onSelect: () => setSelectedOrder(o),
                              },
                              {
                                id: "rescore",
                                label: "Recalculate Score",
                                icon: <RefreshCw className="w-3.5 h-3.5 text-slate-500" />,
                                onSelect: () => handleRecalculate(o.id),
                              },
                              {
                                id: "delivered",
                                label: "Mark Delivered",
                                icon: <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />,
                                dividerBefore: true,
                                onSelect: () => handleOutcomeChange(o.id, "delivered"),
                              },
                              {
                                id: "rto",
                                label: "Mark Confirmed RTO",
                                icon: <RotateCcw className="w-3.5 h-3.5" />,
                                danger: true,
                                onSelect: () => handleOutcomeChange(o.id, "rto"),
                              },
                            ]}
                          />
                        </div>
                      </td>
                    </tr>
                  );
                })}
                {data && data.items.length === 0 && (
                  <tr>
                    <td
                      colSpan={8}
                      className="px-6 py-10 text-center text-sm text-slate-500 dark:text-slate-400"
                    >
                      No orders match your filters.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Pagination */}
      {data && data.total > data.page_size && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600 dark:text-slate-400">
          <span className="tabular-nums">
            Page <strong className="text-slate-900 dark:text-slate-200">{data.page}</strong> of{" "}
            <strong className="text-slate-900 dark:text-slate-200">{totalPages}</strong> ({data.total} orders)
          </span>
          <div className="flex items-center gap-2">
            <button
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-40 transition-colors"
            >
              <ChevronLeft className="w-3.5 h-3.5" /> Previous
            </button>
            <button
              disabled={page * data.page_size >= data.total}
              onClick={() => setPage((p) => p + 1)}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-40 transition-colors"
            >
              Next <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      )}

      {/* Order Risk Explanation Slide-Over Drawer */}
      {selectedOrder && (
        <div
          className="fixed inset-0 z-50 flex justify-end"
          role="dialog"
          aria-modal="true"
          aria-label="Order Risk Explanation"
        >
          <div
            className="fixed inset-0 bg-slate-950/50 backdrop-blur-[2px]"
            onClick={() => setSelectedOrder(null)}
          />
          <div className="relative animate-drawer-in w-full max-w-lg bg-white dark:bg-[#0f172a] border-l border-slate-200 dark:border-slate-800 shadow-2xl h-full flex flex-col z-10">
            {/* Drawer Header */}
            <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-start justify-between gap-3 shrink-0">
              <div className="space-y-1">
                <div className="flex items-center gap-2.5 flex-wrap">
                  <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                    {selectedOrder.external_order_id}
                  </h2>
                  <RiskBadge category={pred?.risk_category} />
                </div>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Order Risk Explanation &amp; Lifecycle Controls
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedOrder(null)}
                aria-label="Close drawer"
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Drawer Body */}
            <div className="flex-1 overflow-y-auto p-6 space-y-6">
              {/* Calibrated Probability Gauge */}
              {pred ? (
                <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-900/90 border border-slate-200/80 dark:border-slate-800 space-y-3">
                  <div className="flex items-end justify-between gap-2">
                    <div>
                      <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                        Calibrated RTO Probability
                      </div>
                      <div className="text-3xl font-bold tabular-nums text-slate-900 dark:text-white mt-0.5">
                        {pred.risk_percentage}%
                      </div>
                    </div>
                    <StatusBadge status={pred.suggested_action} />
                  </div>
                  <div className="w-full h-3 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all duration-500 ${
                        pred.risk_category === "HIGH"
                          ? "bg-gradient-to-r from-amber-500 to-rose-500"
                          : pred.risk_category === "MEDIUM"
                          ? "bg-gradient-to-r from-emerald-500 to-amber-500"
                          : "bg-emerald-500"
                      }`}
                      style={{
                        width: `${Math.min(100, Math.max(2, Number(pred.risk_percentage || 0)))}%`,
                      }}
                    />
                  </div>
                  <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
                    <span>0% (Low Risk)</span>
                    <span>Model: {pred.model_version}</span>
                    <span>100% (High Risk)</span>
                  </div>
                  <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed pt-1 border-t border-slate-200/80 dark:border-slate-800">
                    {pred.explanation_summary}
                  </p>
                </div>
              ) : (
                <div className="p-4 rounded-xl border border-dashed border-slate-300 dark:border-slate-700 text-xs text-slate-500 dark:text-slate-400 text-center space-y-2">
                  <p>This order has not been scored yet.</p>
                  <button
                    onClick={() => handleRecalculate(selectedOrder.id)}
                    disabled={scoringId === selectedOrder.id}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-xs font-medium"
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                    Score Order Now
                  </button>
                </div>
              )}

              {/* Order Metadata Grid */}
              <div className="space-y-2.5">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Order Details
                </h3>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200/70 dark:border-slate-800">
                    <div className="text-slate-500 dark:text-slate-400">Customer</div>
                    <div className="font-semibold text-slate-900 dark:text-slate-100 mt-0.5 truncate">
                      {selectedOrder.external_customer_id}
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200/70 dark:border-slate-800">
                    <div className="text-slate-500 dark:text-slate-400">Pincode</div>
                    <div className="font-semibold tabular-nums text-slate-900 dark:text-slate-100 mt-0.5">
                      {selectedOrder.pincode}
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200/70 dark:border-slate-800">
                    <div className="text-slate-500 dark:text-slate-400">Order Value</div>
                    <div className="font-semibold tabular-nums text-slate-900 dark:text-slate-100 mt-0.5">
                      {formatINR(selectedOrder.order_value)}
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200/70 dark:border-slate-800">
                    <div className="text-slate-500 dark:text-slate-400">Payment</div>
                    <div className="mt-1">
                      <PaymentBadge method={selectedOrder.payment_method} />
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200/70 dark:border-slate-800 col-span-2 flex items-center justify-between gap-2">
                    <div>
                      <div className="text-slate-500 dark:text-slate-400">Category</div>
                      <div className="font-semibold text-slate-900 dark:text-slate-100 mt-0.5">
                        {selectedOrder.product_category}
                      </div>
                    </div>
                    <StatusBadge status={selectedOrder.outcome_status} />
                  </div>
                </div>
              </div>

              {/* Risk Factor Horizontal Bar Visualization */}
              {pred && pred.feature_contributions.length > 0 && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      Top Risk Factors
                    </h3>
                    <div className="flex items-center gap-3 text-[11px] text-slate-500 dark:text-slate-400">
                      <span className="inline-flex items-center gap-1">
                        <span className="w-2 h-2 rounded-full bg-rose-500" /> Raises risk
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <span className="w-2 h-2 rounded-full bg-emerald-500" /> Lowers risk
                      </span>
                    </div>
                  </div>
                  <div className="space-y-2.5">
                    {pred.feature_contributions.map((fc) => {
                      const pct = fc.impact_on_probability * 100;
                      const isPositive = fc.impact_on_probability > 0;
                      const widthPct = Math.min(
                        100,
                        Math.max(4, (Math.abs(fc.impact_on_probability) / maxImpact) * 100)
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
                              className={`font-semibold tabular-nums ${
                                isPositive
                                  ? "text-rose-600 dark:text-rose-400"
                                  : "text-emerald-600 dark:text-emerald-400"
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
                            Observed value: <strong className="text-slate-700 dark:text-slate-300">{String(fc.value)}</strong>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>

            {/* Drawer Footer Actions */}
            <div className="p-4 border-t border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/70 flex flex-wrap items-center justify-between gap-3 shrink-0">
              <button
                type="button"
                onClick={() => handleRecalculate(selectedOrder.id)}
                disabled={scoringId === selectedOrder.id}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-xs font-semibold transition-colors disabled:opacity-60"
              >
                <RefreshCw
                  className={`w-3.5 h-3.5 ${
                    scoringId === selectedOrder.id ? "animate-spin" : ""
                  }`}
                />
                {scoringId === selectedOrder.id ? "Scoring..." : "Recalculate Score"}
              </button>

              <label className="text-xs text-slate-600 dark:text-slate-400 flex items-center gap-2">
                <span>Outcome:</span>
                <select
                  value={selectedOrder.outcome_status}
                  onChange={(e) => handleOutcomeChange(selectedOrder.id, e.target.value)}
                  className="ui-input px-2.5 py-1.5 text-xs"
                >
                  <option value="pending">Pending</option>
                  <option value="delivered">Delivered</option>
                  <option value="rto">RTO</option>
                  <option value="cancelled_pre_shipment">Cancelled Pre-Ship</option>
                  <option value="unresolved">Unresolved</option>
                </select>
              </label>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
