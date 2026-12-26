"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { FileUp, FlaskConical, ImagePlus, KeyRound, X } from "lucide-react";
import clsx from "clsx";
import { formatBytes } from "@/lib/format";
import { getAccessCode, setAccessCode } from "@/lib/session";

const SAMPLES = [
  { file: "bengali-cash-memo.jpg", label: "বাংলা cash memo" },
  { file: "english-invoice.jpg", label: "Invoice with errors" },
  { file: "mixed-tailor-memo.jpg", label: "Mixed memo + VAT" },
];

const ACCEPTED_TYPES = ["image/jpeg", "image/png", "image/webp", "application/pdf"];
const ACCEPTED_EXT = /\.(jpe?g|png|webp|pdf)$/i;

interface Props {
  busy: boolean;
  connecting: boolean;
  demo: boolean;
  onDemoChange: (value: boolean) => void;
  maxFileSizeMb: number;
  maxFiles: number;
  aiConfigured: boolean | null;
  accessCodeRequired: boolean;
  onSubmit: (files: File[], demo: boolean) => void;
}

export default function Uploader({ busy, connecting, demo, onDemoChange, maxFileSizeMb, maxFiles, aiConfigured, accessCodeRequired, onSubmit }: Props) {
  const [files, setFiles] = useState<File[]>([]);
  const [rejected, setRejected] = useState<string[]>([]);
  const [dragging, setDragging] = useState(false);
  const [code, setCode] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => setCode(getAccessCode()), []);
  const needsCode = accessCodeRequired && !demo;

  const trySample = async (name: string) => {
    setRejected([]);
    try {
      const res = await fetch(`/samples/${name}`);
      if (!res.ok) throw new Error();
      onSubmit([new File([await res.blob()], name, { type: "image/jpeg" })], demo);
    } catch {
      setRejected(["Could not load the sample receipt."]);
    }
  };

  const addFiles = useCallback(
    (incoming: FileList | File[]) => {
      const accepted: File[] = [];
      const problems: string[] = [];
      Array.from(incoming).forEach((file) => {
        if (!ACCEPTED_TYPES.includes(file.type) && !ACCEPTED_EXT.test(file.name)) {
          problems.push(`${file.name}: unsupported type (use JPG, PNG, WEBP or PDF)`);
        } else if (file.size > maxFileSizeMb * 1024 * 1024) {
          problems.push(`${file.name}: larger than ${maxFileSizeMb} MB`);
        } else if (file.size === 0) {
          problems.push(`${file.name}: file is empty`);
        } else {
          accepted.push(file);
        }
      });
      setFiles((current) => {
        const merged = [...current];
        accepted.forEach((file) => {
          if (!merged.some((f) => f.name === file.name && f.size === file.size)) merged.push(file);
        });
        if (merged.length > maxFiles) {
          problems.push(`Only ${maxFiles} files per upload — extra files were skipped.`);
          return merged.slice(0, maxFiles);
        }
        return merged;
      });
      setRejected(problems);
    },
    [maxFileSizeMb, maxFiles],
  );

  const submit = () => {
    if (!files.length || busy || (needsCode && !code)) return;
    onSubmit(files, demo);
    setFiles([]);
    setRejected([]);
  };

  return (
    <div className="card p-5">
      <div
        role="button"
        tabIndex={0}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          if (e.dataTransfer.files?.length) addFiles(e.dataTransfer.files);
        }}
        className={clsx(
          "flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition",
          dragging ? "border-brand-500 bg-brand-50" : "border-slate-200 bg-slate-50/60 hover:border-slate-300 hover:bg-slate-50",
        )}
      >
        <span className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-white shadow-card">
          <ImagePlus className="h-5 w-5 text-slate-600" />
        </span>
        <p className="text-sm font-medium text-slate-800">Drop receipts, invoices or cash memos here</p>
        <p className="mt-1 text-xs text-slate-500">
          রসিদ / চালান এখানে ছেড়ে দিন · JPG, PNG, WEBP or PDF · up to {maxFileSizeMb} MB each · {maxFiles} files max
        </p>
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".jpg,.jpeg,.png,.webp,.pdf,image/jpeg,image/png,image/webp,application/pdf"
          className="hidden"
          onChange={(e) => {
            if (e.target.files) addFiles(e.target.files);
            e.target.value = "";
          }}
        />
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-slate-500">
        No receipt handy? Try a sample:
        {SAMPLES.map((s) => (
          <button
            key={s.file}
            type="button"
            disabled={busy || (needsCode && !code)}
            onClick={() => trySample(s.file)}
            className="rounded-full border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-50 disabled:opacity-50"
          >
            {s.label}
          </button>
        ))}
      </div>

      {files.length > 0 && (
        <ul className="mt-4 divide-y divide-slate-100 rounded-lg border border-slate-200">
          {files.map((file, index) => (
            <li key={`${file.name}-${file.size}`} className="flex items-center justify-between px-3 py-2 text-sm">
              <span className="truncate text-slate-700">{file.name}</span>
              <span className="ml-3 flex items-center gap-3 text-xs text-slate-400">
                {formatBytes(file.size)}
                <button
                  type="button"
                  aria-label={`Remove ${file.name}`}
                  onClick={() => setFiles((current) => current.filter((_, i) => i !== index))}
                  className="rounded p-1 hover:bg-slate-100 hover:text-slate-700"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}

      {rejected.length > 0 && (
        <div className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">
          {rejected.map((r) => (
            <p key={r}>{r}</p>
          ))}
        </div>
      )}

      {demo && files.length > 0 && (
        <p className="mt-3 rounded-lg bg-violet-50 px-3 py-2 text-xs text-violet-800">
          Demo Mode does not read your own files. It shows made-up sample data instead.
        </p>
      )}
      {needsCode && (
        <label className="mt-3 flex items-center gap-2 text-xs text-slate-600">
          <KeyRound className="h-4 w-4 shrink-0" /> Access code
          <input
            className="input max-w-[220px] py-1.5"
            type="password"
            autoComplete="off"
            placeholder="Needed for real AI extraction"
            value={code}
            onChange={(e) => {
              setCode(e.target.value.trim());
              setAccessCode(e.target.value.trim());
            }}
          />
        </label>
      )}

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <label className="flex cursor-pointer select-none items-center gap-2.5 text-sm text-slate-700">
          <button
            type="button"
            role="switch"
            aria-checked={demo}
            onClick={() => onDemoChange(!demo)}
            className={clsx("relative h-5 w-9 rounded-full transition", demo ? "bg-brand-500" : "bg-slate-300")}
          >
            <span
              className={clsx(
                "absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-all",
                demo ? "left-[18px]" : "left-0.5",
              )}
            />
          </button>
          <FlaskConical className="h-4 w-4 text-slate-500" />
          Demo / Mock Mode
          <span className="text-xs text-slate-400">
            {demo ? "sample data, no API key used" : aiConfigured === false ? "no API key on server!" : "real AI extraction"}
          </span>
        </label>
        <button type="button" className="btn-primary" disabled={!files.length || busy || (needsCode && !code)} onClick={submit}>
          <FileUp className="h-4 w-4" />
          {connecting ? "Connecting…" : busy ? "Processing…" : `Extract ${files.length || ""} ${files.length === 1 ? "file" : "files"}`.replace("  ", " ")}
        </button>
      </div>
    </div>
  );
}
