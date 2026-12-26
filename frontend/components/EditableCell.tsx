"use client";

import { useEffect, useRef, useState } from "react";
import clsx from "clsx";
import type { Severity } from "@/lib/types";
import { normalizeDigits, parseAmount } from "@/lib/format";

type Kind = "text" | "number" | "date";

interface Props {
  value: string | number | null;
  kind?: Kind;
  display?: string;
  placeholder?: string;
  align?: "left" | "right";
  highlight?: Severity | null;
  title?: string;
  className?: string;
  onCommit: (value: string | number | null) => void;
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

export default function EditableCell({
  value,
  kind = "text",
  display,
  placeholder = "—",
  align = "left",
  highlight = null,
  title,
  className,
  onCommit,
}: Props) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (editing) inputRef.current?.select();
  }, [editing]);

  const start = () => {
    setDraft(value === null || value === undefined ? "" : String(value));
    setError(null);
    setEditing(true);
  };

  const commit = () => {
    const raw = draft.trim();
    if (kind === "number") {
      const parsed = parseAmount(raw);
      if (parsed !== null && Number.isNaN(parsed)) {
        setError("Enter a valid number");
        return;
      }
      if (parsed !== value) onCommit(parsed);
    } else if (kind === "date") {
      const normalized = normalizeDigits(raw);
      if (normalized && !ISO_DATE.test(normalized)) {
        setError("Use YYYY-MM-DD");
        return;
      }
      if ((normalized || null) !== value) onCommit(normalized || null);
    } else if ((raw || null) !== value) {
      onCommit(raw || null);
    }
    setEditing(false);
    setError(null);
  };

  const shown = display ?? (value === null || value === undefined || value === "" ? null : String(value));

  if (editing) {
    return (
      <div className="relative">
        <input
          ref={inputRef}
          value={draft}
          inputMode={kind === "number" ? "decimal" : undefined}
          placeholder={kind === "date" ? "YYYY-MM-DD" : undefined}
          onChange={(e) => {
            setDraft(e.target.value);
            setError(null);
          }}
          onBlur={commit}
          onKeyDown={(e) => {
            if (e.key === "Enter") commit();
            if (e.key === "Escape") {
              setEditing(false);
              setError(null);
            }
          }}
          className={clsx(
            "w-full rounded-md border bg-white px-2 py-1 text-sm outline-none ring-2",
            error ? "border-red-400 ring-red-100" : "border-brand-500 ring-brand-100",
            align === "right" && "text-right tabular",
          )}
        />
        {error && (
          <span className="absolute left-0 top-full z-10 mt-1 whitespace-nowrap rounded bg-red-600 px-1.5 py-0.5 text-[10px] text-white">
            {error}
          </span>
        )}
      </div>
    );
  }

  return (
    <button
      type="button"
      onClick={start}
      title={title ?? "Click to edit"}
      className={clsx(
        "w-full rounded-md px-2 py-1 text-sm transition hover:bg-slate-100",
        align === "right" ? "text-right tabular" : "text-left",
        highlight === "error" && "bg-red-100/70 text-red-800 ring-1 ring-inset ring-red-300 hover:bg-red-100",
        highlight === "warning" && "bg-amber-100/70 text-amber-900 ring-1 ring-inset ring-amber-300 hover:bg-amber-100",
        !shown && "italic text-slate-400",
        className,
      )}
    >
      {shown ?? placeholder}
    </button>
  );
}
