"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { AlertCircle, ArrowLeft, Loader2 } from "lucide-react";
import FilePreview from "@/components/FilePreview";
import InvoiceEditor from "@/components/InvoiceEditor";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { InvoiceRecord } from "@/lib/types";

export default function InvoicePage() {
  const params = useParams<{ id: string }>();
  const id = params?.id;
  const [record, setRecord] = useState<InvoiceRecord | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [fileUrl, setFileUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    let url: string | null = null;
    setRecord(null);
    setError(null);
    setFileUrl(null);
    (async () => {
      try {
        const loaded = await api.get(id);
        if (cancelled) return;
        setRecord(loaded);
        if (!loaded.has_file) return;
        const blob = await api.file(id).catch(() => null); // the data is still useful without the preview
        if (cancelled || !blob) return;
        url = URL.createObjectURL(blob);
        setFileUrl(url);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load the invoice");
      }
    })();
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [id]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link href="/history" className="btn-ghost -ml-3">
          <ArrowLeft className="h-4 w-4" /> Back to history
        </Link>
        {record && (
          <span className="text-xs text-slate-400">
            {record.filename} · processed {formatDateTime(record.created_at)}
          </span>
        )}
      </div>

      {error && (
        <div className="card flex flex-col items-center gap-2 p-10 text-center text-sm text-slate-600">
          <AlertCircle className="h-6 w-6 text-red-500" />
          {error}
        </div>
      )}

      {!error && !record && (
        <div className="card flex items-center justify-center gap-2 p-16 text-sm text-slate-500">
          <Loader2 className="h-5 w-5 animate-spin" /> Loading invoice…
        </div>
      )}

      {record && (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
          <div className="xl:sticky xl:top-20 xl:h-[calc(100vh-6rem)]">
            <FilePreview
              key={fileUrl ?? "none"}
              url={fileUrl}
              mimeType={record.mime_type}
              filename={record.filename}
            />
          </div>
          <InvoiceEditor record={record} onSaved={setRecord} />
        </div>
      )}
    </div>
  );
}
