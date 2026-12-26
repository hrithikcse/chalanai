/**
 * Per-browser session. The random workspace key keeps each visitor's invoices private;
 * the access code (only needed on servers that set one) unlocks real AI extraction.
 */
const WORKSPACE = "chalanai.workspace";
const ACCESS_CODE = "chalanai.accessCode";
const memory = new Map<string, string>(); // fallback when storage is blocked

function read(key: string): string | null {
  try {
    return window.localStorage.getItem(key) ?? memory.get(key) ?? null;
  } catch {
    return memory.get(key) ?? null;
  }
}

function write(key: string, value: string) {
  memory.set(key, value);
  try {
    window.localStorage.setItem(key, value);
  } catch {
    /* private mode: the session lasts until the tab closes */
  }
}

export function workspaceKey(): string {
  const existing = read(WORKSPACE);
  if (existing) return existing;
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  const key = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  write(WORKSPACE, key);
  return key;
}

export const getAccessCode = () => read(ACCESS_CODE) ?? "";
export const setAccessCode = (code: string) => write(ACCESS_CODE, code);
