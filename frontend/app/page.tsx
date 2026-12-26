"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AlertCircle, FileSpreadsheet, FileText, Loader2, RotateCw, Sparkles, Trash } from "lucide-react";
import clsx from "clsx";
import Uploader from "@/components/Uploader";
import FilePreview from "@/components/FilePreview";
import InvoiceEditor from "@/components/InvoiceEditor";
import StatusBadge from "@/components/StatusBadge";
import { api } from "@/lib/api";
import { getAccessCode } from "@/lib/session";
import { formatMoney } from "@/lib/format";
import type { ExportFormat, Health, InvoiceRecord } from "@/lib/types";

interface Entry {
  key: string;
  filename: string;
  mimeType: string;
  previewUrl: string;
  file: File;
  state: "processing" | "done" | "failed";
  record: InvoiceRecord | null;
  error: string | null;
}

let counter = 0;
const PARALLEL_UPLOADS = 3;
const WAKE_UP_MS = 120_000;

export default function HomePage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [waking, setWaking] = useState(false);
  const [demo, setDemo] = useState(false);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [batchError, setBatchError] = useState<string | null>(null);
  const [exporting, setExporting] = useState<ExportFormat | null>(null);
  const urlsRef = useRef<string[]>([]);

  useEffect(() => {
    let cancelled = false;
    const slow = setTimeout(() => setWaking(true), 3000);
    // A free server sleeps when idle and needs about a minute to start, so keep trying before giving up
    const connect = async () => {
      const deadline = Date.now() + WAKE_UP_MS;
      while (!cancelled) {
        try {
          const h = await api.health();
          if (cancelled) return;
          setHealth(h);
          setHealthError(null);
          if (!h.ai_configured || h.mock_mode || (h.access_code_required && !getAccessCode())) setDemo(true);
          return;
        } catch (err) {
          if (cancelled) return;
          if (Date.now() > deadline) return setHealthError(err instanceof Error ? err.message : "Connection failed");
          await new Promise((resolve) => setTimeout(resolve, 3000));
        }
      }
    };
    void connect();
    return () => {
      cancelled = true;
      clearTimeout(slow);
      urlsRef.current.forEach((u) => URL.revokeObjectURL(u));
    };
  }, []);

  const processEntries = useCallback(async (batch: Entry[], useDemo: boolean) => {
    setBusy(true);
    setBatchError(null);
    const patch = (key: string, change: Partial<Entry>) =>
      setEntries((current) => current.map((e) => (e.key === key ? { ...e, ...change } : e)));

    const queue = [...batch];
    const worker = async () => {
      for (let entry = queue.shift(); entry; entry = queue.shift()) {
        try {
          const result = await api.extract(entry.file, useDemo);
          if (result.ok && result.invoice) patch(entry.key, { state: "done", record: result.invoice, error: null });
          else patch(entry.key, { state: "failed", error: result.error ?? "Extraction failed." });
        } catch (err) {
          patch(entry.key, { state: "failed", error: err instanceof Error ? err.message : "Upload failed" });
        }
      }
    };
    await Promise.all(Array.from({ length: PARALLEL_UPLOADS }, worker));
    setBusy(false);
  }, []);

  const handleUpload = useCallback(
    (files: File[], useDemo: boolean) => {
      const batch: Entry[] = files.map((file) => {
        const url = URL.createObjectURL(file);
        urlsRef.current.push(url);
        counter += 1;
        return {
          key: `f${counter}`,
          filename: file.name,
          mimeType: file.type || (file.name.toLowerCase().endsWith(".pdf") ? "application/pdf" : "image/jpeg"),
          previewUrl: url,
          file,
          state: "processing",
          record: null,
          error: null,
        };
      });
      setEntries((current) => [...batch, ...current]);
      setSelected(batch[0].key);
      void processEntries(batch, useDemo);
    },
    [processEntries],
  );

  const retry = (entry: Entry) => {
    setEntries((current) => current.map((e) => (e.key === entry.key ? { ...e, state: "processing", error: null } : e)));
    void processEntries([entry], demo);
  };

  const handleSaved = useCallback((record: InvoiceRecord) => {
    setEntries((current) => current.map((e) => (e.record?.id === record.id ? { ...e, record } : e)));
  }, []);

  const doneIds = entries.filter((e) => e.record).map((e) => e.record!.id);
  const active = entries.find((e) => e.key === selected) ?? null;

  const exportAll = async (format: ExportFormat) => {
    setExporting(format);
    setBatchError(null);
    try {
      await api.exportInvoices(doneIds, format);
    } catch (err) {
      setBatchError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setExporting(null);
    }
  };

  const clearSession = () => {
    urlsRef.current.forEach((u) => URL.revokeObjectURL(u));
    urlsRef.current = [];
    setEntries([]);
    setSelected(null);
  };

  return (
    <div className="space-y-6">
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] lg:items-start">
        <div className="pt-2">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-2.5 py-1 text-xs font-medium text-brand-700">
            <Sparkles className="h-3.5 w-3.5" /> AI extraction + math verification
          </span>
          <h1 className="mt-3 text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">
            Turn receipts into clean, verified spreadsheets.
          </h1>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            Upload Bengali or English receipts, invoices, chalans and cash memos. ChalanAI extracts every line item,
            checks that <span className="font-mono text-xs">qty × price</span> and the totals actually add up, and flags
            anything blurry or wrong before you export to Excel.
          </p>
          <div className="mt-4 text-xs text-slate-500">
            {healthError ? (
              <span className="flex items-center gap-1.5 text-red-600">
                <AlertCircle className="h-3.5 w-3.5" /> {healthError}
              </span>
            ) : health ? (
              <span>
                Backend connected · {health.mock_mode ? "server is in mock mode" : `${health.provider} / ${health.model}`}
                {!health.ai_configured && !health.mock_mode && " · no API key set (Demo Mode only)"}
              </span>
            ) : (
              <span className="flex items-center gap-1.5">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />{" "}
                {waking
                  ? "Waking up the free server. This can take about a minute…"
                  : "Connecting to backend…"}
              </span>
            )}
          </div>
        </div>
        <Uploader
          busy={busy || !health}
          connecting={!health}
          demo={demo}
          onDemoChange={setDemo}
          maxFileSizeMb={health?.max_file_size_mb ?? 10}
          maxFiles={health?.max_files_per_request ?? 20}
          aiConfigured={health ? health.ai_configured : null}
          accessCodeRequired={health?.access_code_required ?? false}
          onSubmit={handleUpload}
        />
      </section>

      {batchError && (
        <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
          <AlertCircle className="h-4 w-4" /> {batchError}
        </div>
      )}

      {entries.length > 0 && (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex max-w-full gap-2 overflow-x-auto pb-1">
              {entries.map((entry) => (
                <button
                  key={entry.key}
                  onClick={() => setSelected(entry.key)}
                  className={clsx(
                    "flex shrink-0 items-center gap-2 rounded-lg border px-3 py-2 text-left text-sm transition",
                    entry.key === selected
                      ? "border-slate-900 bg-white shadow-card"
                      : "border-slate-200 bg-white/60 hover:bg-white",
                  )}
                >
                  <span className="max-w-[160px] truncate">
                    <span className="block truncate font-medium text-slate-800">
                      {entry.record?.data.vendor_name || entry.filename}
                    </span>
                    <span className="block text-xs text-slate-400 tabular">
                      {entry.record ? formatMoney(entry.record.data.grand_total) : entry.filename}
                    </span>
                  </span>
                  <StatusBadge
                    size="sm"
                    status={entry.state === "processing" ? "processing" : entry.state === "failed" ? "failed" : entry.record!.status}
                  />
                </button>
              ))}
            </div>
            <div className="flex items-center gap-2">
              <button className="btn-ghost" onClick={clearSession} disabled={busy}>
                <Trash className="h-4 w-4" /> Clear
              </button>
              <button className="btn-secondary" disabled={!doneIds.length || exporting !== null} onClick={() => exportAll("csv")}>
                {exporting === "csv" ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />}
                All as CSV
              </button>
              <button className="btn-primary" disabled={!doneIds.length || exporting !== null} onClick={() => exportAll("xlsx")}>
                {exporting === "xlsx" ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileSpreadsheet className="h-4 w-4" />}
                Export {doneIds.length} to Excel
              </button>
            </div>
          </div>

          {active && (
            <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
              <div className="xl:sticky xl:top-20 xl:h-[calc(100vh-6rem)]">
                <FilePreview key={active.key} url={active.previewUrl} mimeType={active.mimeType} filename={active.filename} />
              </div>
              <div>
                {active.state === "processing" && (
                  <div className="card flex min-h-[420px] flex-col items-center justify-center gap-3 text-sm text-slate-500">
                    <Loader2 className="h-6 w-6 animate-spin text-brand-500" />
                    Reading receipt and checking the math…
                  </div>
                )}
                {active.state === "failed" && (
                  <div className="card flex min-h-[240px] flex-col items-center justify-center gap-2 p-6 text-center">
                    <AlertCircle className="h-6 w-6 text-red-500" />
                    <p className="text-sm font-medium text-slate-800">Could not process {active.filename}</p>
                    <p className="max-w-md text-sm text-slate-500">{active.error}</p>
                    <button className="btn-secondary mt-2" disabled={busy} onClick={() => retry(active)}>
                      <RotateCw className="h-4 w-4" /> Try again
                    </button>
                  </div>
                )}
                {active.state === "done" && active.record && <InvoiceEditor record={active.record} onSaved={handleSaved} />}
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
