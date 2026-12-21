import L from "leaflet";
import React, { useEffect, useMemo, useRef, useState } from "react";
import { MapPin, Search, X } from "lucide-react";
import { formatINR } from "../components/RiskBadge";
import { Skeleton, TableSkeleton } from "../components/Skeleton";
import { StatusBadge } from "../components/StatusBadge";
import { apiClient } from "../services/api";

interface PincodeRow {
  pincode: string;
  eligible_orders: number;
  delivered_orders: number;
  rto_orders: number;
  rto_rate: number;
  cod_share: number;
  avg_order_value: number;
  reliable_sample: boolean;
  data_source: string;
  geocoded: boolean;
  geocoding_source: string | null;
  city: string | null;
  state: string | null;
  lat: number | null;
  lng: number | null;
}

interface StateSummaryRow {
  state: string;
  pincode_count: number;
  eligible_orders: number;
  delivered_orders: number;
  rto_orders: number;
  rto_rate: number;
}

export const PincodeHeatmapPage: React.FC = () => {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [minSamples, setMinSamples] = useState(5);
  const [selectedState, setSelectedState] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapInstanceRef = useRef<L.Map | null>(null);

  useEffect(() => {
    const params = new URLSearchParams({ min_samples: String(minSamples) });
    if (selectedState) {
      params.set("state", selectedState);
    }
    setLoading(true);
    apiClient
      .get(`/analytics/pincodes?${params.toString()}`)
      .then((res) => setData(res.data))
      .finally(() => setLoading(false));
  }, [minSamples, selectedState]);

  const filteredPincodes: PincodeRow[] = useMemo(() => {
    const rows: PincodeRow[] = data?.pincodes || [];
    const q = searchQuery.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(
      (p) =>
        p.pincode.toLowerCase().includes(q) ||
        (p.city || "").toLowerCase().includes(q) ||
        (p.state || "").toLowerCase().includes(q)
    );
  }, [data, searchQuery]);

  useEffect(() => {
    if (!data || !mapContainerRef.current) return;

    if (mapInstanceRef.current) {
      mapInstanceRef.current.stop();
      mapInstanceRef.current.off();
      mapInstanceRef.current.remove();
      mapInstanceRef.current = null;
    }

    const map = L.map(mapContainerRef.current).setView([22.5, 79.0], 5);
    mapInstanceRef.current = map;

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution:
        '&copy; OpenStreetMap contributors | Pincode centroids: <a href="https://www.geonames.org/" target="_blank" rel="noreferrer">GeoNames</a> (CC BY 4.0)',
    }).addTo(map);

    const geocoded = filteredPincodes.filter(
      (p) => p.geocoded && typeof p.lat === "number" && typeof p.lng === "number"
    );

    const latLngs: [number, number][] = [];
    geocoded.forEach((p) => {
      const lat = p.lat as number;
      const lng = p.lng as number;
      latLngs.push([lat, lng]);

      const color = !p.reliable_sample
        ? "#64748b"
        : p.rto_rate >= 40
        ? "#dc2626"
        : p.rto_rate >= 25
        ? "#d97706"
        : "#059669";

      L.circleMarker([lat, lng], {
        radius: Math.min(22, Math.max(7, Math.sqrt(p.eligible_orders) * 2.5)),
        fillColor: color,
        color: "#1e293b",
        weight: 1,
        opacity: 0.9,
        fillOpacity: 0.65,
      })
        .bindPopup(
          `<strong>Pincode ${p.pincode}</strong> (${p.city || "Unknown"}, ${p.state || ""})<br/>
          Historical RTO Rate: <strong>${p.rto_rate}%</strong><br/>
          Eligible Orders: ${p.eligible_orders} (${p.rto_orders} RTO / ${p.delivered_orders} Delivered)<br/>
          COD Share: ${p.cod_share}% | Avg Order: ${formatINR(p.avg_order_value)}<br/>
          Status: ${p.reliable_sample ? "Verified sample" : "Low sample (< threshold)"}`
        )
        .addTo(map);
    });

    if (latLngs.length === 1) {
      map.setView(latLngs[0], 10, { animate: false });
    } else if (latLngs.length > 1) {
      map.fitBounds(L.latLngBounds(latLngs), {
        padding: [32, 32],
        maxZoom: 11,
        animate: false,
      });
    }

    return () => {
      if (mapInstanceRef.current) {
        mapInstanceRef.current.stop();
        mapInstanceRef.current.off();
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
      }
    };
  }, [data, filteredPincodes]);

  const stateSummary: StateSummaryRow[] = data?.state_summary || [];
  const availableStates: string[] = data?.available_states || [];

  return (
    <div className="space-y-5">
      {/* Header & Filter Bar */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Pincode Historical RTO Heatmap
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-0.5">
            Pan-India pincode RTO rates with sample-size reliability indicators
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search pincode or city..."
              className="ui-input text-xs pl-8 pr-3 py-2 w-48"
            />
          </div>

          <select
            aria-label="Filter by state"
            value={selectedState}
            onChange={(e) => setSelectedState(e.target.value)}
            className="ui-input text-xs px-3 py-2"
          >
            <option value="">All States ({availableStates.length})</option>
            {availableStates.map((st) => (
              <option key={st} value={st}>
                {st}
              </option>
            ))}
          </select>

          <label className="text-xs text-slate-600 dark:text-slate-300 flex items-center gap-2 bg-white dark:bg-slate-900 px-3 py-1.5 border border-slate-300 dark:border-slate-700 rounded-lg">
            <span>Min sample:</span>
            <input
              type="number"
              min={1}
              max={50}
              value={minSamples}
              onChange={(e) => setMinSamples(Math.max(1, Number(e.target.value)))}
              className="w-14 px-2 py-0.5 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded text-slate-900 dark:text-slate-100 tabular-nums"
            />
          </label>
        </div>
      </div>

      {/* Map Coverage Info Strip */}
      {data && (
        <div className="px-4 py-2.5 rounded-xl bg-white dark:bg-[#111827] border border-slate-200 dark:border-slate-800 text-xs text-slate-600 dark:text-slate-400 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <MapPin className="w-3.5 h-3.5 text-indigo-500 shrink-0" />
            <span>{data.map_coverage_note}</span>
          </div>
          {data.geocoder_attribution_url && (
            <a
              href={data.geocoder_attribution_url}
              target="_blank"
              rel="noreferrer"
              className="text-indigo-600 dark:text-indigo-400 hover:underline whitespace-nowrap font-medium"
            >
              {data.geocoder_source || "GeoNames (CC BY 4.0)"}
            </a>
          )}
        </div>
      )}

      {/* Split Layout: Map + State Summary Cards */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Map Container */}
        <div className="xl:col-span-8 ui-card p-3 relative overflow-hidden">
          {loading && !data ? (
            <Skeleton className="w-full h-[430px] rounded-lg" />
          ) : (
            <div className="relative">
              <div
                ref={mapContainerRef}
                className="w-full h-[430px] rounded-lg z-0"
              />
              {/* Compact Floating Legend Strip */}
              <div className="absolute bottom-3 left-3 right-3 sm:right-auto z-[400] flex flex-wrap items-center gap-x-3.5 gap-y-1.5 px-3 py-2 rounded-lg bg-white/90 dark:bg-slate-900/90 backdrop-blur-md border border-slate-200/80 dark:border-slate-700/80 shadow-md text-[11px] text-slate-700 dark:text-slate-200 pointer-events-none">
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-red-600" />
                  High (&ge;40%)
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-amber-600" />
                  Moderate (25–39%)
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-emerald-600" />
                  Lower (&lt;25%)
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-slate-500" />
                  Low sample (&lt;{minSamples})
                </span>
              </div>
            </div>
          )}
        </div>

        {/* State Summary Side Panel */}
        <div className="xl:col-span-4 ui-card p-4 flex flex-col max-h-[456px]">
          <div className="flex items-center justify-between gap-2 pb-3 border-b border-slate-200 dark:border-slate-800 shrink-0">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
              State-Level RTO Summary
            </h2>
            {selectedState && (
              <button
                type="button"
                onClick={() => setSelectedState("")}
                className="inline-flex items-center gap-1 text-[11px] font-medium text-indigo-600 dark:text-indigo-400 hover:underline"
              >
                <X className="w-3 h-3" />
                Clear
              </button>
            )}
          </div>

          <div className="flex-1 overflow-y-auto pt-3 grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-2 gap-2.5 pr-1">
            {stateSummary.slice(0, 14).map((st) => {
              const active = selectedState === st.state;
              return (
                <button
                  key={st.state}
                  type="button"
                  onClick={() => setSelectedState(active ? "" : st.state)}
                  className={`text-left p-3 rounded-xl border text-xs transition-all ${
                    active
                      ? "border-indigo-500 bg-indigo-50/80 dark:bg-indigo-500/15 shadow-sm"
                      : "border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/60 hover:border-slate-300 dark:hover:border-slate-700"
                  }`}
                >
                  <div
                    className="font-semibold text-slate-900 dark:text-slate-100 truncate"
                    title={st.state}
                  >
                    {st.state}
                  </div>
                  <div className="mt-1 flex items-baseline justify-between gap-1 tabular-nums">
                    <span className="text-[11px] text-slate-500 dark:text-slate-400">
                      RTO Rate
                    </span>
                    <span
                      className={`text-sm font-bold ${
                        st.rto_rate >= 40
                          ? "text-rose-600 dark:text-rose-400"
                          : st.rto_rate >= 25
                          ? "text-amber-600 dark:text-amber-400"
                          : "text-emerald-600 dark:text-emerald-400"
                      }`}
                    >
                      {st.rto_rate}%
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
                    {st.eligible_orders} orders · {st.pincode_count} pin
                    {st.pincode_count === 1 ? "" : "s"}
                  </div>
                </button>
              );
            })}
            {stateSummary.length === 0 && (
              <div className="col-span-2 py-10 text-center text-xs text-slate-500 dark:text-slate-400">
                No state data available yet.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Pincodes Table */}
      {loading && !data ? (
        <TableSkeleton rows={6} cols={8} />
      ) : (
        <div className="ui-card overflow-hidden">
          <div className="overflow-x-auto max-h-[480px]">
            <table className="w-full text-sm text-left">
              <thead className="sticky top-0 z-10">
                <tr>
                  <th className="ui-th">Pincode</th>
                  <th className="ui-th">District / State</th>
                  <th className="ui-th">Eligible Orders</th>
                  <th className="ui-th">RTO / Delivered</th>
                  <th className="ui-th">Historical RTO Rate</th>
                  <th className="ui-th">COD Share</th>
                  <th className="ui-th">Avg Value</th>
                  <th className="ui-th">Reliability</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {filteredPincodes.map((p) => (
                  <tr
                    key={p.pincode}
                    className="hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors"
                  >
                    <td className="px-3.5 py-3 font-semibold tabular-nums text-slate-900 dark:text-slate-100">
                      {p.pincode}
                    </td>
                    <td className="px-3.5 py-3 text-xs text-slate-600 dark:text-slate-300">
                      {p.geocoded ? (
                        `${p.city || "Unknown"}, ${p.state || ""}`
                      ) : (
                        <StatusBadge
                          status="unresolved"
                          label="Unmapped (Table Only)"
                        />
                      )}
                    </td>
                    <td className="px-3.5 py-3 tabular-nums">{p.eligible_orders}</td>
                    <td className="px-3.5 py-3 text-xs tabular-nums text-slate-600 dark:text-slate-300">
                      {p.rto_orders} / {p.delivered_orders}
                    </td>
                    <td
                      className={`px-3.5 py-3 font-semibold tabular-nums ${
                        p.rto_rate >= 40
                          ? "text-rose-600 dark:text-rose-400"
                          : p.rto_rate >= 25
                          ? "text-amber-600 dark:text-amber-400"
                          : "text-emerald-600 dark:text-emerald-400"
                      }`}
                    >
                      {p.rto_rate}%
                    </td>
                    <td className="px-3.5 py-3 tabular-nums">{p.cod_share}%</td>
                    <td className="px-3.5 py-3 tabular-nums">
                      {formatINR(p.avg_order_value)}
                    </td>
                    <td className="px-3.5 py-3">
                      <StatusBadge
                        status={
                          p.reliable_sample ? "seller_derived" : "insufficient_data"
                        }
                      />
                    </td>
                  </tr>
                ))}
                {filteredPincodes.length === 0 && (
                  <tr>
                    <td
                      colSpan={8}
                      className="px-6 py-10 text-center text-xs text-slate-500 dark:text-slate-400"
                    >
                      No pincodes match the current filter.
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
