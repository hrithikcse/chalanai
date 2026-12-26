"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AlertCircle, ExternalLink, FileSpreadsheet, FileText, Inbox, Loader2, Search, Trash2 } from "lucide-react";
import clsx from "clsx";
import StatusBadge from "@/components/StatusBadge";
import { LIST_LIMIT, api } from "@/lib/api";
import { formatDate, formatDateTime, formatMoney } from "@/lib/format";
import type { ExportFormat, InvoiceStatus, InvoiceSummary } from "@/lib/types";

export default function HistoryPage() {
  const [q, setQ] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [status, setStatus] = useState<InvoiceStatus | "">("");
  const [rows, setRows] = useState<InvoiceSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [exporting, setExporting] = useState<ExportFormat | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.list({ q, date_from: dateFrom, date_to: dateTo, status });
      setRows(data);
      setSelected((current) => new Set(Array.from(current).filter((id) => data.some((r) => r.id === id))));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load history");
    } finally {
      setLoading(false);
    }
  }, [q, dateFrom, dateTo, status]);

  useEffect(() => {
    const t = setTimeout(load, 300); // debounce search typing
    return () => clearTimeout(t);
  }, [load]);

  const toggle = (id: string) =>
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const allSelected = rows.length > 0 && rows.every((r) => selected.has(r.id));
  const exportIds = selected.size ? Array.from(selected) : rows.map((r) => r.id);

  const doExport = async (format: ExportFormat) => {
    if (!exportIds.length) return;
    setExporting(format);
    setError(null);
    try {
      await api.exportInvoices(exportIds, format);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setExporting(null);
    }
  };

  const remove = async (row: InvoiceSummary) => {
    if (!window.confirm(`Delete "${row.vendor_name || row.filename}" from history? This cannot be undone.`)) return;
    try {
      await api.remove(row.id);
      setRows((current) => current.filter((r) => r.id !== row.id));
      setSelected((current) => {
        const next = new Set(current);
        next.delete(row.id);
        return next;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  };

  // Never add different currencies together
  const totals = new Map<string, number>();
  rows
    .filter((r) => r.grand_total !== null && (!selected.size || selected.has(r.id)))
    .forEach((r) => totals.set(r.currency || "BDT", (totals.get(r.currency || "BDT") ?? 0) + r.grand_total!));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Invoice history</h1>
          <p className="text-sm text-slate-500">Search, filter by date and export processed receipts.</p>
        </div>
        <div className="flex items-center gap-2">
          <button className="btn-secondary" disabled={!exportIds.length || exporting !== null} onClick={() => doExport("csv")}>
            {exporting === "csv" ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />}
            CSV
          </button>
          <button className="btn-primary" disabled={!exportIds.length || exporting !== null} onClick={() => doExport("xlsx")}>
            {exporting === "xlsx" ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileSpreadsheet className="h-4 w-4" />}
            Export {selected.size ? `${selected.size} selected` : `all ${rows.length}`}
          </button>
        </div>
      </div>

      <div className="card grid gap-3 p-4 md:grid-cols-[minmax(0,2fr)_repeat(3,minmax(0,1fr))]">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            className="input pl-9"
            placeholder="Search vendor, invoice no. or file name"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </div>
        <input className="input" type="date" aria-label="From date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        <input className="input" type="date" aria-label="To date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        <select className="input" aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value as InvoiceStatus | "")}>
          <option value="">All statuses</option>
          <option value="verified">Verified</option>
          <option value="needs_review">Needs review</option>
        </select>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
          <AlertCircle className="h-4 w-4" /> {error}
        </div>
      )}

      <div className="card overflow-x-auto">
        <table className="w-full min-w-[760px] text-sm">
          <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
            <tr>
              <th className="w-10 px-4 py-3">
                <input
                  type="checkbox"
                  aria-label="Select all"
                  checked={allSelected}
                  onChange={() => setSelected(allSelected ? new Set() : new Set(rows.map((r) => r.id)))}
                />
              </th>
              <th className="px-2 py-3">Vendor</th>
              <th className="px-2 py-3">Invoice No.</th>
              <th className="px-2 py-3">Invoice date</th>
              <th className="px-2 py-3 text-right">Grand total</th>
              <th className="px-2 py-3">Status</th>
              <th className="px-2 py-3">Processed</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((row) => (
              <tr key={row.id} className={clsx("hover:bg-slate-50/70", selected.has(row.id) && "bg-brand-50/40")}>
                <td className="px-4 py-2.5">
                  <input type="checkbox" aria-label="Select row" checked={selected.has(row.id)} onChange={() => toggle(row.id)} />
                </td>
                <td className="px-2 py-2.5">
                  <Link href={`/invoices/${row.id}`} className="font-medium text-slate-800 hover:text-brand-600">
                    {row.vendor_name || <span className="italic text-slate-400">Unknown vendor</span>}
                  </Link>
                  <div className="truncate text-xs text-slate-400">
                    {row.filename}
                    {row.source === "demo" && " · demo"}
                  </div>
                </td>
                <td className="px-2 py-2.5 text-slate-600">{row.invoice_number || "—"}</td>
                <td className="px-2 py-2.5 text-slate-600">{formatDate(row.date)}</td>
                <td className="px-2 py-2.5 text-right font-medium tabular">{formatMoney(row.grand_total)}</td>
                <td className="px-2 py-2.5">
                  <StatusBadge size="sm" status={row.status} />
                </td>
                <td className="px-2 py-2.5 text-xs text-slate-500">{formatDateTime(row.created_at)}</td>
                <td className="px-4 py-2.5">
                  <div className="flex justify-end gap-1">
                    <Link href={`/invoices/${row.id}`} className="btn-ghost px-2 py-1" aria-label="Open">
                      <ExternalLink className="h-4 w-4" />
                    </Link>
                    <button className="btn-ghost px-2 py-1 hover:text-red-600" aria-label="Delete" onClick={() => remove(row)}>
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
          {rows.length > 0 && (
            <tfoot className="border-t border-slate-200 bg-slate-50 text-sm">
              <tr>
                <td colSpan={4} className="px-4 py-2.5 text-slate-500">
                  {selected.size ? `${selected.size} selected` : `${rows.length} invoices`}
                  {rows.length >= LIST_LIMIT && " (newest only — use the filters to see older ones)"}
                </td>
                <td className="px-2 py-2.5 text-right font-semibold tabular">{totals.size === 0 && "—"}
                  {Array.from(totals, ([currency, sum]) => (
                    <span key={currency} className="block whitespace-nowrap">
                      {formatMoney(sum)} {currency}
                    </span>
                  ))}
                </td>
                <td colSpan={3} />
              </tr>
            </tfoot>
          )}
        </table>
        {loading && (
          <div className="flex items-center justify-center gap-2 p-8 text-sm text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading…
          </div>
        )}
        {!loading && rows.length === 0 && !error && (
          <div className="flex flex-col items-center gap-2 p-12 text-sm text-slate-500">
            <Inbox className="h-6 w-6" />
            No invoices found.{" "}
            <Link href="/" className="font-medium text-brand-600 hover:underline">
              Upload some receipts
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}
