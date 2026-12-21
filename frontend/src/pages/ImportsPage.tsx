import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Loader2,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { TableSkeleton } from "../components/Skeleton";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../components/Toast";
import { ExpandableSearch } from "../components/ui/ExpandableSearch";
import { HoldToConfirmButton } from "../components/ui/HoldToConfirmButton";
import { MagneticButton } from "../components/ui/MagneticButton";
import { apiClient, extractApiError } from "../services/api";
import type { DataImportItem } from "../types/api";

interface CsvPreviewData {
  detected_columns: string[];
  required_fields: string[];
  optional_fields: string[];
  suggested_mapping: Record<string, string | null>;
  missing_required_after_auto_map: string[];
  sample_rows: Array<Record<string, string>>;
}

export const ImportsPage: React.FC = () => {
  const toast = useToast();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [imports, setImports] = useState<DataImportItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [file, setFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isSynthetic, setIsSynthetic] = useState(false);
  const [preview, setPreview] = useState<CsvPreviewData | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [previewing, setPreviewing] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [latestResult, setLatestResult] = useState<DataImportItem | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<DataImportItem | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [historySearch, setHistorySearch] = useState("");

  const loadHistory = async () => {
    try {
      const res = await apiClient.get<DataImportItem[]>("/imports");
      setImports(res.data);
    } catch (err: any) {
      toast.error(extractApiError(err, "Failed to load import history."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const handleFileChange = (selected: File | null) => {
    if (selected && !selected.name.toLowerCase().endsWith(".csv")) {
      const msg = "Please select a valid .csv file.";
      setError(msg);
      toast.error(msg);
      return;
    }
    setFile(selected);
    setPreview(null);
    setMapping({});
    setError(null);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    const dropped = e.dataTransfer.files?.[0] || null;
    handleFileChange(dropped);
  };

  const handleConfirmDelete = async () => {
    if (!confirmDelete) return;
    const target = confirmDelete;
    setDeletingId(target.id);
    setError(null);
    try {
      const res = await apiClient.delete<{
        deleted_import_id: number;
        filename: string;
        deleted_orders: number;
      }>(`/imports/${target.id}`);
      if (latestResult?.id === target.id) {
        setLatestResult(null);
      }
      setConfirmDelete(null);
      toast.success(
        `Deleted "${res.data.filename}" and ${res.data.deleted_orders} associated order${
          res.data.deleted_orders === 1 ? "" : "s"
        }.`
      );
      await loadHistory();
    } catch (err: any) {
      const msg = extractApiError(err, "Failed to delete CSV import.");
      setError(msg);
      toast.error(msg);
    } finally {
      setDeletingId(null);
    }
  };

  const handlePreview = async () => {
    if (!file) return;
    setPreviewing(true);
    setError(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await apiClient.post<CsvPreviewData>("/imports/preview", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setPreview(res.data);
      const initMap: Record<string, string> = {};
      Object.entries(res.data.suggested_mapping).forEach(([target, src]) => {
        if (src) initMap[target] = src;
      });
      setMapping(initMap);
      toast.info(`Detected ${res.data.detected_columns.length} columns in ${file.name}.`);
    } catch (err: any) {
      const msg = extractApiError(err, "Could not preview CSV file.");
      setError(msg);
      toast.error(msg);
    } finally {
      setPreviewing(false);
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      if (Object.keys(mapping).length > 0) {
        formData.append("column_mapping", JSON.stringify(mapping));
      }
      const res = await apiClient.post<DataImportItem>(
        `/imports/csv?is_synthetic=${isSynthetic}`,
        formData,
        {
          headers: { "Content-Type": "multipart/form-data" },
          timeout: 120000,
        }
      );
      setLatestResult(res.data);
      setFile(null);
      setPreview(null);
      setMapping({});
      if (fileInputRef.current) fileInputRef.current.value = "";
      toast.success(
        `Imported ${res.data.successful_rows} orders from "${res.data.filename}".`
      );
      await loadHistory();
    } catch (err: any) {
      const msg = extractApiError(err, "CSV upload failed.");
      setError(msg);
      toast.error(msg);
    } finally {
      setUploading(false);
    }
  };

  const handleDownloadSample = async () => {
    try {
      const res = await apiClient.get("/demo/sample-csv", { responseType: "blob" });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement("a");
      a.href = url;
      a.download = "sample_orders_template.csv";
      a.click();
      window.URL.revokeObjectURL(url);
      toast.success("Sample CSV template downloaded.");
    } catch (err: any) {
      toast.error(extractApiError(err, "Failed to download sample CSV."));
    }
  };

  const missingRequired = preview
    ? preview.required_fields.filter((f) => !mapping[f])
    : [];

  const filteredImports = historySearch.trim()
    ? imports.filter(
        (imp) =>
          imp.filename.toLowerCase().includes(historySearch.trim().toLowerCase()) ||
          imp.source.toLowerCase().includes(historySearch.trim().toLowerCase())
      )
    : imports;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            CSV Data Import &amp; Column Mapper
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-0.5">
            Upload Shopify, WooCommerce, Shiprocket, or custom order CSVs, map columns interactively, and validate before saving
          </p>
        </div>
        <button
          onClick={handleDownloadSample}
          className="inline-flex items-center gap-2 px-3.5 py-2 bg-white dark:bg-slate-900 hover:bg-slate-50 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200 border border-slate-200 dark:border-slate-700 rounded-lg text-xs font-semibold transition-colors"
        >
          <Download className="w-3.5 h-3.5" />
          Download Sample CSV
        </button>
      </div>

      {/* Upload Dropzone & Mapper Form */}
      <form onSubmit={handleUpload} className="ui-card p-5 space-y-5">
        <div className="text-xs text-slate-600 dark:text-slate-400">
          Required fields:{" "}
          <code className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-200 font-mono text-[11px]">
            order_id, order_date, pincode, order_value, payment_method, customer_id, product_category, order_status
          </code>
        </div>

        {error && (
          <div className="p-3 bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 text-rose-700 dark:text-rose-300 text-xs rounded-lg">
            {error}
          </div>
        )}

        {/* Drag & Drop Dropzone */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`relative cursor-pointer rounded-xl border-2 border-dashed p-7 text-center transition-all ${
            isDragging
              ? "border-indigo-500 bg-indigo-50/70 dark:bg-indigo-500/10"
              : file
              ? "border-emerald-400/80 dark:border-emerald-500/50 bg-emerald-50/40 dark:bg-emerald-500/5"
              : "border-slate-300 dark:border-slate-700 hover:border-indigo-400 dark:hover:border-indigo-500/60 bg-slate-50/60 dark:bg-slate-900/40"
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".csv"
            className="hidden"
            onChange={(e) => handleFileChange(e.target.files?.[0] || null)}
          />
          <div className="flex flex-col items-center gap-2">
            <div
              className={`w-11 h-11 rounded-xl flex items-center justify-center ${
                file
                  ? "bg-emerald-100 dark:bg-emerald-500/20 text-emerald-600 dark:text-emerald-400"
                  : "bg-indigo-100 dark:bg-indigo-500/15 text-indigo-600 dark:text-indigo-400"
              }`}
            >
              {file ? (
                <FileSpreadsheet className="w-5 h-5" />
              ) : (
                <Upload className="w-5 h-5" />
              )}
            </div>
            {file ? (
              <>
                <div className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
                  <span>{file.name}</span>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      handleFileChange(null);
                      if (fileInputRef.current) fileInputRef.current.value = "";
                    }}
                    aria-label="Remove selected file"
                    className="p-0.5 rounded hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-500"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
                <div className="text-xs text-slate-500 dark:text-slate-400">
                  {(file.size / 1024).toFixed(1)} KB · Ready to preview and map columns
                </div>
              </>
            ) : (
              <>
                <div className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                  Drop your orders CSV here, or click to browse
                </div>
                <div className="text-xs text-slate-500 dark:text-slate-400">
                  Supports Shopify, WooCommerce, Shiprocket, and custom spreadsheets (.csv)
                </div>
              </>
            )}
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={isSynthetic}
              onChange={(e) => setIsSynthetic(e.target.checked)}
              className="rounded border-slate-300 dark:border-slate-600 text-indigo-600 focus:ring-indigo-500"
            />
            Tag batch as sandbox / test dataset
          </label>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              disabled={!file || previewing}
              onClick={handlePreview}
              className="inline-flex items-center gap-2 px-4 py-2 bg-slate-900 dark:bg-slate-800 hover:bg-slate-800 dark:hover:bg-slate-700 text-white rounded-lg text-sm font-medium disabled:opacity-50 transition-colors"
            >
              {previewing && <Loader2 className="w-4 h-4 animate-spin" />}
              {previewing ? "Inspecting..." : "1. Preview & Map Columns"}
            </button>
            <MagneticButton disabled={!file || uploading || missingRequired.length > 0}>
              <button
                type="submit"
                disabled={!file || uploading || missingRequired.length > 0}
                className="inline-flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm font-medium shadow-sm shadow-indigo-600/20 disabled:opacity-50 transition-colors"
              >
                {uploading && <Loader2 className="w-4 h-4 animate-spin" />}
                {uploading ? "Validating & Importing..." : "2. Validate & Import CSV"}
              </button>
            </MagneticButton>
          </div>
        </div>

        {/* Collapsible Column Mapper Card */}
        {preview && (
          <details
            open
            className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 overflow-hidden"
          >
            <summary className="cursor-pointer px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-sm font-semibold text-slate-900 dark:text-white select-none">
              <span>
                Column Mapping ({preview.detected_columns.length} columns detected)
              </span>
              {missingRequired.length > 0 ? (
                <span className="inline-flex items-center gap-1.5 text-xs text-rose-600 dark:text-rose-400 font-medium">
                  <AlertTriangle className="w-3.5 h-3.5" />
                  Missing: {missingRequired.join(", ")}
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 text-xs text-emerald-600 dark:text-emerald-400 font-medium">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  All required fields mapped
                </span>
              )}
            </summary>

            <div className="p-4 pt-2 border-t border-slate-200/80 dark:border-slate-800 space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                {preview.required_fields.map((field) => (
                  <div
                    key={field}
                    className="p-3 bg-white dark:bg-slate-900 rounded-lg border border-slate-200/80 dark:border-slate-800"
                  >
                    <label className="block font-semibold text-slate-800 dark:text-slate-200 mb-1.5">
                      {field} <span className="text-rose-500">*</span>
                    </label>
                    <select
                      value={mapping[field] || ""}
                      onChange={(e) =>
                        setMapping({ ...mapping, [field]: e.target.value })
                      }
                      className="ui-input w-full px-2.5 py-1.5 text-xs"
                    >
                      <option value="">-- Select CSV Column --</option>
                      {preview.detected_columns.map((col) => (
                        <option key={col} value={col}>
                          {col}
                        </option>
                      ))}
                    </select>
                  </div>
                ))}
              </div>

              <details className="text-xs">
                <summary className="cursor-pointer font-medium text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200">
                  Optional fields ({preview.optional_fields.length})
                </summary>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3 mt-2.5">
                  {preview.optional_fields.map((field) => (
                    <div
                      key={field}
                      className="p-2.5 bg-white dark:bg-slate-900 rounded-lg border border-slate-200/80 dark:border-slate-800"
                    >
                      <label className="block font-medium text-slate-700 dark:text-slate-300 mb-1">
                        {field}
                      </label>
                      <select
                        value={mapping[field] || ""}
                        onChange={(e) =>
                          setMapping({ ...mapping, [field]: e.target.value })
                        }
                        className="ui-input w-full px-2 py-1 text-xs"
                      >
                        <option value="">(Unmapped)</option>
                        {preview.detected_columns.map((col) => (
                          <option key={col} value={col}>
                            {col}
                          </option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>
              </details>

              {preview.sample_rows.length > 0 && (
                <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
                  <div className="px-3 py-2 bg-slate-100 dark:bg-slate-800/80 text-xs font-semibold text-slate-700 dark:text-slate-200">
                    Sample Rows Preview (first {preview.sample_rows.length} rows)
                  </div>
                  <table className="w-full text-xs text-left">
                    <thead>
                      <tr>
                        {preview.detected_columns.map((col) => (
                          <th key={col} className="ui-th py-2 px-2.5">
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                      {preview.sample_rows.map((row, idx) => (
                        <tr key={idx}>
                          {preview.detected_columns.map((col) => (
                            <td
                              key={col}
                              className="px-2.5 py-2 whitespace-nowrap text-slate-700 dark:text-slate-300"
                            >
                              {row[col]}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </details>
        )}
      </form>

      {/* Latest Import Summary */}
      {latestResult && (
        <div className="ui-card p-5 border-indigo-200 dark:border-indigo-500/30 space-y-3 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-semibold text-slate-900 dark:text-white">
              Latest Import Result — {latestResult.filename}
            </div>
            <StatusBadge status={latestResult.status} />
          </div>
          <div className="flex flex-wrap gap-4 text-xs text-slate-600 dark:text-slate-400 tabular-nums">
            <span>
              Total: <strong className="text-slate-900 dark:text-white">{latestResult.total_rows}</strong>
            </span>
            <span>
              Saved: <strong className="text-emerald-600 dark:text-emerald-400">{latestResult.successful_rows}</strong>
            </span>
            <span>
              Duplicates Skipped: <strong className="text-amber-600 dark:text-amber-400">{latestResult.duplicate_rows}</strong>
            </span>
            <span>
              Failed: <strong className="text-rose-600 dark:text-rose-400">{latestResult.failed_rows}</strong>
            </span>
          </div>
          {latestResult.errors.length > 0 && (
            <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30">
              <div className="text-xs font-semibold text-rose-700 dark:text-rose-300 mb-1">
                Validation Errors
              </div>
              <ul className="list-disc pl-5 text-xs text-rose-700 dark:text-rose-300 max-h-40 overflow-auto space-y-0.5">
                {latestResult.errors.map((err, idx) => (
                  <li key={idx}>
                    Row {err.row} ({err.field}): {err.message}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {latestResult.warnings.length > 0 && (
            <div className="p-3 rounded-lg bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/30">
              <div className="text-xs font-semibold text-amber-700 dark:text-amber-300 mb-1">
                Warnings
              </div>
              <ul className="list-disc pl-5 text-xs text-amber-800 dark:text-amber-200 max-h-32 overflow-auto space-y-0.5">
                {latestResult.warnings.slice(0, 15).map((w, idx) => (
                  <li key={idx}>
                    Row {w.row} ({w.field}): {w.message}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Import History Table */}
      {loading ? (
        <TableSkeleton rows={4} cols={8} />
      ) : (
        <div className="ui-card overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                Import History
              </h2>
              <span className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                {filteredImports.length} batch{filteredImports.length === 1 ? "" : "es"}
              </span>
            </div>
            <ExpandableSearch
              value={historySearch}
              onChange={setHistorySearch}
              placeholder="Filter filenames..."
              ariaLabel="Filter import history by filename"
            />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead>
                <tr>
                  <th className="ui-th">File</th>
                  <th className="ui-th">Source</th>
                  <th className="ui-th">Status</th>
                  <th className="ui-th">Total</th>
                  <th className="ui-th">Saved</th>
                  <th className="ui-th">Duplicates</th>
                  <th className="ui-th">Failed</th>
                  <th className="ui-th">Data Type</th>
                  <th className="ui-th text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {filteredImports.map((imp) => (
                  <tr
                    key={imp.id}
                    className="hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors"
                  >
                    <td className="px-3.5 py-3 font-medium text-slate-900 dark:text-slate-100 whitespace-nowrap">
                      {imp.filename}
                    </td>
                    <td className="px-3.5 py-3">
                      <StatusBadge status={imp.source} />
                    </td>
                    <td className="px-3.5 py-3">
                      <StatusBadge status={imp.status} />
                    </td>
                    <td className="px-3.5 py-3 tabular-nums">{imp.total_rows}</td>
                    <td className="px-3.5 py-3 tabular-nums font-medium text-emerald-600 dark:text-emerald-400">
                      {imp.successful_rows}
                    </td>
                    <td className="px-3.5 py-3 tabular-nums text-amber-600 dark:text-amber-400">
                      {imp.duplicate_rows}
                    </td>
                    <td className="px-3.5 py-3 tabular-nums text-rose-600 dark:text-rose-400">
                      {imp.failed_rows}
                    </td>
                    <td className="px-3.5 py-3">
                      <StatusBadge
                        status={imp.is_synthetic ? "demo_seed" : "csv_upload"}
                        label={imp.is_synthetic ? "Store Data" : "CSV Upload"}
                      />
                    </td>
                    <td className="px-3.5 py-3 text-right whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => setConfirmDelete(imp)}
                        disabled={deletingId === imp.id}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-rose-200 dark:border-rose-500/30 text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-500/10 hover:bg-rose-100 dark:hover:bg-rose-500/20 disabled:opacity-50 transition-colors"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                        {deletingId === imp.id ? "Deleting..." : "Delete"}
                      </button>
                    </td>
                  </tr>
                ))}
                {filteredImports.length === 0 && (
                  <tr>
                    <td
                      colSpan={9}
                      className="px-6 py-10 text-center text-sm text-slate-500 dark:text-slate-400"
                    >
                      {imports.length === 0
                        ? "No CSV imports yet. Upload your first order file above."
                        : "No imports match your search filter."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Confirmation Delete Modal */}
      {confirmDelete && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-[2px] p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-import-title"
        >
          <div className="bg-white dark:bg-[#111827] rounded-2xl shadow-2xl max-w-md w-full p-6 space-y-4 border border-slate-200 dark:border-slate-800">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-rose-50 dark:bg-rose-500/15 text-rose-600 dark:text-rose-400 flex items-center justify-center shrink-0">
                <Trash2 className="w-5 h-5" />
              </div>
              <div>
                <h2
                  id="delete-import-title"
                  className="text-base font-bold text-slate-900 dark:text-white"
                >
                  Delete Uploaded CSV?
                </h2>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                  This action cannot be undone.
                </p>
              </div>
            </div>

            <div className="text-sm text-slate-700 dark:text-slate-300 space-y-3">
              <p>
                Are you sure you want to delete{" "}
                <span className="font-semibold text-slate-900 dark:text-white">
                  {confirmDelete.filename}
                </span>{" "}
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  ({confirmDelete.is_synthetic ? "Store Data" : "CSV Upload"})
                </span>
                ?
              </p>
              <p className="text-xs text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 rounded-lg p-3 leading-relaxed">
                {confirmDelete.successful_rows > 0
                  ? `This will permanently delete the import record and all ${confirmDelete.successful_rows} imported orders (along with their outcomes, predictions, and interventions).`
                  : "This import saved 0 orders. Deleting it will only remove this import history entry."}
              </p>
            </div>

            <div className="flex items-start justify-end gap-2.5 pt-1">
              <button
                type="button"
                onClick={() => setConfirmDelete(null)}
                disabled={deletingId !== null}
                className="px-4 py-2 text-xs font-medium rounded-lg border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-50 transition-colors"
              >
                Cancel
              </button>
              <HoldToConfirmButton
                label="Hold to Delete"
                holdingLabel="Deleting..."
                variant="danger"
                holdDurationMs={1200}
                loading={deletingId === confirmDelete.id}
                disabled={deletingId !== null}
                icon={<Trash2 className="w-3.5 h-3.5" />}
                onConfirm={handleConfirmDelete}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
