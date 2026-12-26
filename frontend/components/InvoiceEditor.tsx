"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  Check,
  Copy,
  CloudOff,
  FileSpreadsheet,
  FileText,
  Info,
  Loader2,
  Plus,
  Trash2,
} from "lucide-react";
import Link from "next/link";
import clsx from "clsx";
import EditableCell from "./EditableCell";
import StatusBadge from "./StatusBadge";
import { api } from "@/lib/api";
import { Autosaver } from "@/lib/autosave";
import { formatMoney, formatQty } from "@/lib/format";
import type { ExportFormat, InvoiceData, InvoiceRecord, LineItem, Severity, ValidationIssue } from "@/lib/types";

interface Props {
  record: InvoiceRecord;
  onSaved?: (record: InvoiceRecord) => void;
}

type SaveState = "idle" | "saving" | "saved" | "error";
const RANK: Record<Severity, number> = { info: 0, warning: 1, error: 2 };

function worst(issues: ValidationIssue[]): Severity | null {
  const visible = issues.filter((i) => i.severity !== "info");
  if (!visible.length) return null;
  return visible.reduce((acc, i) => (RANK[i.severity] > RANK[acc] ? i.severity : acc), visible[0].severity);
}

/** Keyed by invoice, so switching receipts can never mix one invoice's state into another. */
export default function InvoiceEditor(props: Props) {
  return <Editor key={props.record.id} {...props} />;
}

function Editor({ record, onSaved }: Props) {
  const [data, setData] = useState<InvoiceData>(record.data);
  const [validation, setValidation] = useState(record.validation);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [saveError, setSaveError] = useState<string | null>(null);
  const [exporting, setExporting] = useState<ExportFormat | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const onSavedRef = useRef(onSaved);
  onSavedRef.current = onSaved;

  const [saver] = useState(
    () =>
      new Autosaver<InvoiceData, InvoiceRecord>(
        (value) => api.update(record.id, value),
        (saved, latest) => {
          onSavedRef.current?.(saved);
          if (!latest) return;
          setValidation(saved.validation);
          setSaveState("saved");
        },
        (err) => {
          setSaveState("error");
          setSaveError(err instanceof Error ? err.message : "Could not save changes");
        },
      ),
  );

  // Save pending edits when this invoice is closed, the tab is hidden or the page unloads
  useEffect(() => {
    const flush = () => void saver.flush().catch(() => undefined);
    window.addEventListener("pagehide", flush);
    return () => {
      window.removeEventListener("pagehide", flush);
      flush();
    };
  }, [saver]);

  const update = (next: InvoiceData) => {
    setData(next);
    setSaveState("saving");
    setSaveError(null);
    saver.schedule(next);
  };

  const setField = <K extends keyof InvoiceData>(key: K, value: InvoiceData[K]) => {
    // A manually edited field is no longer "unreadable"
    update({ ...data, [key]: value, unreadable_fields: data.unreadable_fields.filter((f) => f !== key) });
  };

  const setItem = (index: number, key: keyof LineItem, value: string | number | null) => {
    const items = data.line_items.map((item, i) => (i === index ? { ...item, [key]: value } : item));
    const path = `line_items[${index}].${key}`;
    update({
      ...data,
      line_items: items,
      unreadable_fields: data.unreadable_fields.filter((f) => f !== path && !(key === "name" && f === `line_items[${index}]`)),
    });
  };

  const addRow = () =>
    update({ ...data, line_items: [...data.line_items, { name: null, quantity: 1, unit_price: null, subtotal: null }] });

  const removeRow = (index: number) => {
    // Re-index unreadable paths for rows after the removed one
    const unreadable = data.unreadable_fields
      .filter((f) => !f.startsWith(`line_items[${index}]`))
      .map((f) => {
        const m = f.match(/^line_items\[(\d+)\](.*)$/);
        if (!m) return f;
        const row = Number(m[1]);
        return row > index ? `line_items[${row - 1}]${m[2]}` : f;
      });
    update({ ...data, line_items: data.line_items.filter((_, i) => i !== index), unreadable_fields: unreadable });
  };

  const issuesFor = useMemo(() => {
    return (row: number | null, field?: string) =>
      validation.issues.filter((i) => i.row === row && (field === undefined || i.field === field));
  }, [validation.issues]);

  const cellHighlight = (row: number | null, field: string) => worst(issuesFor(row, field));
  const cellTitle = (row: number | null, field: string) =>
    issuesFor(row, field)
      .map((i) => i.message)
      .join("\n") || undefined;

  const doExport = async (format: ExportFormat) => {
    try {
      await saver.flush();
    } catch (err) {
      setExportError(err instanceof Error ? err.message : "Save failed");
      return;
    }
    setExporting(format);
    setExportError(null);
    try {
      await api.exportInvoices([record.id], format);
    } catch (err) {
      setExportError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setExporting(null);
    }
  };

  const difference = validation.difference;
  const totalsMismatch = cellHighlight(null, "grand_total") === "error";

  return (
    <div className="card flex flex-col">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-3">
        <div className="flex items-center gap-2">
          <StatusBadge status={validation.status} />
          {record.source === "demo" && (
            <span className="rounded-full bg-violet-50 px-2 py-0.5 text-[11px] font-medium text-violet-700 ring-1 ring-inset ring-violet-200">
              Demo data
            </span>
          )}
          <SaveIndicator state={saveState} error={saveError} />
        </div>
        <div className="flex items-center gap-2">
          <button className="btn-secondary" disabled={exporting !== null} onClick={() => doExport("csv")}>
            {exporting === "csv" ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />}
            CSV
          </button>
          <button className="btn-primary" disabled={exporting !== null} onClick={() => doExport("xlsx")}>
            {exporting === "xlsx" ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileSpreadsheet className="h-4 w-4" />}
            Export Excel
          </button>
        </div>
      </div>
      {record.duplicate_of && (
        <p className="flex items-center gap-2 border-b border-amber-100 bg-amber-50 px-5 py-2 text-xs text-amber-800">
          <Copy className="h-3.5 w-3.5 shrink-0" />
          <span>
            This looks like a receipt you already added.{" "}
            <Link href={`/invoices/${record.duplicate_of}`} className="font-medium underline">
              Open the earlier one
            </Link>
          </span>
        </p>
      )}
      {exportError && <p className="border-b border-red-100 bg-red-50 px-5 py-2 text-xs text-red-700">{exportError}</p>}

      {/* Invoice fields */}
      <div className="grid grid-cols-2 gap-x-4 gap-y-3 px-5 py-4 md:grid-cols-4">
        <Field label="Vendor / Shop" className="col-span-2">
          <EditableCell
            value={data.vendor_name}
            highlight={cellHighlight(null, "vendor_name")}
            title={cellTitle(null, "vendor_name")}
            onCommit={(v) => setField("vendor_name", v as string | null)}
            className="font-medium"
          />
        </Field>
        <Field label="Date">
          <EditableCell
            value={data.date}
            kind="date"
            highlight={cellHighlight(null, "date")}
            title={cellTitle(null, "date")}
            onCommit={(v) => setField("date", v as string | null)}
          />
        </Field>
        <Field label="Invoice No.">
          <EditableCell
            value={data.invoice_number}
            highlight={cellHighlight(null, "invoice_number")}
            title={cellTitle(null, "invoice_number")}
            onCommit={(v) => setField("invoice_number", v as string | null)}
          />
        </Field>
      </div>

      {/* Line items */}
      <div className="overflow-x-auto border-y border-slate-100">
        <table className="w-full min-w-[620px] text-sm">
          <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
            <tr>
              <th className="w-10 px-3 py-2">#</th>
              <th className="px-1 py-2">Item</th>
              <th className="w-20 px-1 py-2 text-right">Qty</th>
              <th className="w-28 px-1 py-2 text-right">Unit Price</th>
              <th className="w-32 px-1 py-2 text-right">Subtotal</th>
              <th className="w-10 px-2 py-2" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.line_items.map((item, index) => {
              const rowSeverity = worst(issuesFor(index));
              return (
                <tr
                  key={index}
                  className={clsx(
                    "group",
                    rowSeverity === "error" && "bg-red-50",
                    rowSeverity === "warning" && "bg-amber-50",
                  )}
                  title={issuesFor(index).map((i) => i.message).join("\n") || undefined}
                >
                  <td className="px-3 py-1.5 text-xs text-slate-400">
                    <span className="flex items-center gap-1">
                      {index + 1}
                      {rowSeverity === "error" && <AlertCircle className="h-3.5 w-3.5 text-red-500" />}
                      {rowSeverity === "warning" && <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />}
                    </span>
                  </td>
                  <td className="px-1 py-1">
                    <EditableCell
                      value={item.name}
                      highlight={cellHighlight(index, "name")}
                      title={cellTitle(index, "name")}
                      onCommit={(v) => setItem(index, "name", v)}
                    />
                  </td>
                  <td className="px-1 py-1">
                    <EditableCell
                      value={item.quantity}
                      kind="number"
                      align="right"
                      display={item.quantity === null ? undefined : formatQty(item.quantity)}
                      highlight={cellHighlight(index, "quantity")}
                      title={cellTitle(index, "quantity")}
                      onCommit={(v) => setItem(index, "quantity", v)}
                    />
                  </td>
                  <td className="px-1 py-1">
                    <EditableCell
                      value={item.unit_price}
                      kind="number"
                      align="right"
                      display={item.unit_price === null ? undefined : formatMoney(item.unit_price)}
                      highlight={cellHighlight(index, "unit_price")}
                      title={cellTitle(index, "unit_price")}
                      onCommit={(v) => setItem(index, "unit_price", v)}
                    />
                  </td>
                  <td className="px-1 py-1">
                    <EditableCell
                      value={item.subtotal}
                      kind="number"
                      align="right"
                      display={item.subtotal === null ? undefined : formatMoney(item.subtotal)}
                      highlight={cellHighlight(index, "subtotal")}
                      title={cellTitle(index, "subtotal")}
                      onCommit={(v) => setItem(index, "subtotal", v)}
                    />
                  </td>
                  <td className="px-2 py-1 text-right">
                    <button
                      aria-label={`Delete row ${index + 1}`}
                      onClick={() => removeRow(index)}
                      className="rounded p-1 text-slate-300 opacity-0 transition hover:bg-red-50 hover:text-red-600 group-hover:opacity-100 focus:opacity-100"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </td>
                </tr>
              );
            })}
            {data.line_items.length === 0 && (
              <tr>
                <td colSpan={6} className="px-3 py-6 text-center text-sm text-slate-400">
                  No line items. Add one below.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <div className="px-5 py-2">
        <button className="btn-ghost px-2 py-1 text-xs" onClick={addRow}>
          <Plus className="h-3.5 w-3.5" /> Add row
        </button>
      </div>

      {/* Totals */}
      <div className="grid gap-4 border-t border-slate-100 px-5 py-4 md:grid-cols-2">
        <IssueList
          issues={validation.issues}
          onConfirm={
            data.unreadable_fields.some((f) => f !== "document")
              ? () => update({ ...data, unreadable_fields: data.unreadable_fields.filter((f) => f === "document") })
              : undefined
          }
        />
        <dl className="space-y-1.5 text-sm">
          <TotalRow label="Items total (calculated)" value={formatMoney(validation.items_total)} />
          <div className="flex items-center justify-between gap-3">
            <dt className="text-slate-500">Discount (−)</dt>
            <dd className="w-36">
              <EditableCell
                value={data.discount}
                kind="number"
                align="right"
                display={data.discount === null ? undefined : formatMoney(data.discount)}
                highlight={cellHighlight(null, "discount")}
                onCommit={(v) => setField("discount", v as number | null)}
              />
            </dd>
          </div>
          <div className="flex items-center justify-between gap-3">
            <dt className="text-slate-500">VAT (+)</dt>
            <dd className="w-36">
              <EditableCell
                value={data.vat}
                kind="number"
                align="right"
                display={data.vat === null ? undefined : formatMoney(data.vat)}
                highlight={cellHighlight(null, "vat")}
                title={cellTitle(null, "vat")}
                onCommit={(v) => setField("vat", v as number | null)}
              />
            </dd>
          </div>
          <TotalRow label="Calculated grand total" value={formatMoney(validation.calculated_grand_total)} strong />
          <div className="flex items-center justify-between gap-3 border-t border-dashed border-slate-200 pt-1.5">
            <dt className="font-medium text-slate-700">Printed grand total {data.currency ? `(${data.currency})` : ""}</dt>
            <dd className="w-36">
              <EditableCell
                value={data.grand_total}
                kind="number"
                align="right"
                display={data.grand_total === null ? undefined : formatMoney(data.grand_total)}
                highlight={cellHighlight(null, "grand_total")}
                title={cellTitle(null, "grand_total")}
                onCommit={(v) => setField("grand_total", v as number | null)}
                className="font-semibold"
              />
            </dd>
          </div>
          <TotalRow
            label="Difference"
            value={difference === null ? "—" : `${difference > 0 ? "+" : ""}${formatMoney(difference)}`}
            tone={difference === null ? "muted" : totalsMismatch ? "bad" : "good"}
          />
        </dl>
      </div>
    </div>
  );
}

function Field({ label, children, className }: { label: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={className}>
      <div className="label mb-1 px-2">{label}</div>
      {children}
    </div>
  );
}

function TotalRow({
  label,
  value,
  strong,
  tone,
}: {
  label: string;
  value: string;
  strong?: boolean;
  tone?: "good" | "bad" | "muted";
}) {
  return (
    <div className="flex items-center justify-between gap-3">
      <dt className={clsx(strong ? "font-medium text-slate-700" : "text-slate-500")}>{label}</dt>
      <dd
        className={clsx(
          "w-36 px-2 text-right tabular",
          strong && "font-medium",
          tone === "good" && "font-medium text-emerald-600",
          tone === "bad" && "font-semibold text-red-600",
          tone === "muted" && "text-slate-400",
        )}
      >
        {value}
      </dd>
    </div>
  );
}

/** The cells are already yellow, so a long list of "Row N … is uncertain" becomes one line. */
function groupUncertainRows(issues: ValidationIssue[]): ValidationIssue[] {
  const uncertain = issues.filter((i) => i.row !== null && i.severity === "warning" && i.message.includes("is uncertain"));
  if (uncertain.length < 4) return [...issues];
  const rows = Array.from(new Set(uncertain.map((i) => i.row! + 1))).sort((a, b) => a - b);
  const summary: ValidationIssue = {
    row: null,
    field: null,
    severity: "warning",
    message: `${rows.length === 1 ? "Row" : "Rows"} ${rows.join(", ")}: some cells are uncertain. Check the yellow cells against the receipt.`,
  };
  return [...issues.filter((i) => !uncertain.includes(i)), summary];
}

/** onConfirm: a person has compared the uncertain cells with the paper. Math errors stay until they are fixed. */
function IssueList({ issues, onConfirm }: { issues: ValidationIssue[]; onConfirm?: () => void }) {
  if (!issues.length) {
    return (
      <div className="flex items-start gap-2 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">
        <Check className="mt-0.5 h-4 w-4 shrink-0" />
        All rows and totals add up. Ready to export.
      </div>
    );
  }
  const sorted = groupUncertainRows(issues).sort((a, b) => RANK[b.severity] - RANK[a.severity]);
  return (
    <ul className="space-y-1.5 text-xs">
      {sorted.map((issue, i) => (
        <li
          key={i}
          className={clsx(
            "flex items-start gap-2 rounded-md px-2.5 py-1.5",
            issue.severity === "error" && "bg-red-50 text-red-700",
            issue.severity === "warning" && "bg-amber-50 text-amber-800",
            issue.severity === "info" && "bg-slate-50 text-slate-500",
          )}
        >
          {issue.severity === "error" && <AlertCircle className="mt-px h-3.5 w-3.5 shrink-0" />}
          {issue.severity === "warning" && <AlertTriangle className="mt-px h-3.5 w-3.5 shrink-0" />}
          {issue.severity === "info" && <Info className="mt-px h-3.5 w-3.5 shrink-0" />}
          {issue.message}
        </li>
      ))}
      {onConfirm && (
        <li>
          <button type="button" className="btn-secondary mt-1 px-2.5 py-1.5 text-xs" onClick={onConfirm}>
            <Check className="h-3.5 w-3.5" /> I checked these against the receipt
          </button>
        </li>
      )}
    </ul>
  );
}

function SaveIndicator({ state, error }: { state: SaveState; error: string | null }) {
  if (state === "idle") return <span className="text-xs text-slate-400">Click any cell to edit</span>;
  if (state === "saving")
    return (
      <span className="flex items-center gap-1 text-xs text-slate-500">
        <Loader2 className="h-3 w-3 animate-spin" /> Saving…
      </span>
    );
  if (state === "saved")
    return (
      <span className="flex items-center gap-1 text-xs text-emerald-600">
        <Check className="h-3 w-3" /> Saved & re-validated
      </span>
    );
  return (
    <span className="flex items-center gap-1 text-xs text-red-600" title={error ?? undefined}>
      <CloudOff className="h-3 w-3" /> {error ?? "Save failed"}
    </span>
  );
}
