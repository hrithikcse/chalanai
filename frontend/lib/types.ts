export type Severity = "error" | "warning" | "info";
export type InvoiceStatus = "verified" | "needs_review";

export interface LineItem {
  name: string | null;
  quantity: number | null;
  unit_price: number | null;
  subtotal: number | null;
}

export interface InvoiceData {
  vendor_name: string | null;
  date: string | null;
  invoice_number: string | null;
  currency: string | null;
  line_items: LineItem[];
  discount: number | null;
  vat: number | null;
  grand_total: number | null;
  unreadable_fields: string[];
}

export interface ValidationIssue {
  row: number | null;
  field: string | null;
  severity: Severity;
  message: string;
}

export interface ValidationResult {
  status: InvoiceStatus;
  items_total: number;
  calculated_grand_total: number;
  printed_grand_total: number | null;
  difference: number | null;
  issues: ValidationIssue[];
}

export interface InvoiceRecord {
  id: string;
  filename: string;
  mime_type: string;
  created_at: string;
  source: "ai" | "demo";
  status: InvoiceStatus;
  data: InvoiceData;
  validation: ValidationResult;
  has_file: boolean;
  duplicate_of: string | null;
}

export interface InvoiceSummary {
  id: string;
  filename: string;
  created_at: string;
  source: "ai" | "demo";
  status: InvoiceStatus;
  vendor_name: string | null;
  date: string | null;
  currency: string | null;
  invoice_number: string | null;
  grand_total: number | null;
}

export interface ExtractResult {
  filename: string;
  ok: boolean;
  error: string | null;
  error_code: string | null;
  invoice: InvoiceRecord | null;
}

export interface Health {
  status: string;
  provider: string;
  model: string;
  ai_configured: boolean;
  mock_mode: boolean;
  access_code_required: boolean;
  max_file_size_mb: number;
  max_files_per_request: number;
}

export type ExportFormat = "xlsx" | "csv";
