import type {
  ExportFormat,
  ExtractResult,
  Health,
  InvoiceData,
  InvoiceRecord,
  InvoiceStatus,
  InvoiceSummary,
} from "./types";
import { getAccessCode, workspaceKey } from "./session";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");

async function errorMessage(res: Response): Promise<string> {
  let message = `Request failed (${res.status})`;
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") message = body.detail;
    else if (Array.isArray(body?.detail)) {
      message = body.detail.map((d: { msg?: string }) => d.msg ?? "Invalid input").join("; ");
    }
  } catch {
    /* response was not JSON — keep the generic message */
  }
  return message;
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  let res: Response;
  try {
    const headers = new Headers(init?.headers);
    headers.set("X-Workspace-Key", workspaceKey());
    res = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new Error(`Cannot reach the backend at ${API_URL}. Is it running?`);
  }
  if (!res.ok) throw new Error(await errorMessage(res));
  return res;
}

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await send(path, init);
  return (await res.json()) as T;
}

function filenameFrom(res: Response, fallback: string): string {
  const header = res.headers.get("Content-Disposition") || "";
  const match = header.match(/filename="?([^";]+)"?/i);
  return match ? match[1] : fallback;
}

/** Most invoices the history page loads at once (the server maximum). */
export const LIST_LIMIT = 1000;

export interface ListParams {
  q?: string;
  date_from?: string;
  date_to?: string;
  status?: InvoiceStatus | "";
}

export const api = {
  health: () => json<Health>("/api/health"),

  /** One file per request: each receipt appears as soon as it is ready and can be retried alone. */
  extract: async (file: File, demo: boolean): Promise<ExtractResult> => {
    const form = new FormData();
    form.append("files", file, file.name);
    form.append("demo", String(demo));
    const headers: Record<string, string> = {};
    const code = getAccessCode();
    if (!demo && code) headers["X-Access-Code"] = /^[\x21-\x7e]+$/.test(code) ? code : "invalid";
    const [result] = await json<ExtractResult[]>("/api/extract", { method: "POST", body: form, headers });
    return result;
  },

  list: (params: ListParams = {}) => {
    const search = new URLSearchParams({ limit: String(LIST_LIMIT) });
    Object.entries(params).forEach(([key, value]) => {
      if (value) search.set(key, value);
    });
    const qs = search.toString();
    return json<InvoiceSummary[]>(`/api/invoices${qs ? `?${qs}` : ""}`);
  },

  get: (id: string) => json<InvoiceRecord>(`/api/invoices/${id}`),

  update: (id: string, data: InvoiceData) =>
    json<InvoiceRecord>(`/api/invoices/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
      keepalive: true, // finish the save even if the page is closing
    }),

  remove: async (id: string) => {
    await send(`/api/invoices/${id}`, { method: "DELETE" });
  },

  /** The original file needs the workspace header, so it is fetched as a blob instead of linked. */
  file: async (id: string): Promise<Blob> => (await send(`/api/invoices/${id}/file`)).blob(),

  exportInvoices: async (ids: string[], format: ExportFormat) => {
    const res = await send("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids, format }),
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filenameFrom(res, `ChalanAI_Export.${format}`);
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
};
