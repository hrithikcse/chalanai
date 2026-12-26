"use client";

import { useState } from "react";
import { FileWarning, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";

interface Props {
  url: string | null;
  mimeType: string;
  filename: string;
}

export default function FilePreview({ url, mimeType, filename }: Props) {
  const [zoom, setZoom] = useState(1);
  const [failed, setFailed] = useState(false);
  const isPdf = mimeType === "application/pdf" || filename.toLowerCase().endsWith(".pdf");

  if (!url || failed) {
    return (
      <div className="card flex h-full min-h-[420px] flex-col items-center justify-center gap-2 p-6 text-center text-sm text-slate-500">
        <FileWarning className="h-6 w-6" />
        Original file preview is not available.
        <span className="text-xs text-slate-400">(Free hosting may have cleared uploaded files after a restart.)</span>
      </div>
    );
  }

  return (
    <div className="card flex h-full flex-col overflow-hidden">
      <div className="flex items-center justify-between border-b border-slate-100 px-3 py-2">
        <span className="truncate text-xs font-medium text-slate-600">{filename}</span>
        {!isPdf && (
          <div className="flex items-center gap-1">
            <button className="btn-ghost px-2 py-1" aria-label="Zoom out" onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))}>
              <ZoomOut className="h-4 w-4" />
            </button>
            <span className="w-10 text-center text-xs tabular text-slate-500">{Math.round(zoom * 100)}%</span>
            <button className="btn-ghost px-2 py-1" aria-label="Zoom in" onClick={() => setZoom((z) => Math.min(4, z + 0.25))}>
              <ZoomIn className="h-4 w-4" />
            </button>
            <button className="btn-ghost px-2 py-1" aria-label="Reset zoom" onClick={() => setZoom(1)}>
              <RotateCcw className="h-4 w-4" />
            </button>
          </div>
        )}
      </div>
      <div className="relative min-h-[420px] flex-1 overflow-auto bg-slate-100">
        {isPdf ? (
          <iframe src={url} title={filename} className="h-full min-h-[640px] w-full" />
        ) : (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={url}
            alt={filename}
            onError={() => setFailed(true)}
            style={{ width: `${zoom * 100}%` }}
            className="mx-auto block max-w-none origin-top"
          />
        )}
      </div>
    </div>
  );
}
