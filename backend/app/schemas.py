"""Pydantic schemas.

`InvoiceData` doubles as the *structured output schema* sent to Gemini / OpenAI.
Every field is required-but-nullable (no defaults) so it is compatible with
OpenAI strict structured outputs as well as Gemini's response_schema.
"""
from typing import Literal, Optional

from pydantic import BaseModel, Field


class LineItem(BaseModel):
    name: Optional[str] = Field(
        description="Item name exactly as printed on the receipt, in Bengali or English. Do not translate."
    )
    quantity: Optional[float] = Field(description="Quantity / number of units as a plain number.")
    unit_price: Optional[float] = Field(description="Price per unit as a plain number, no currency symbol.")
    subtotal: Optional[float] = Field(
        description="Line amount exactly as printed (do not recompute), as a plain number."
    )


class InvoiceData(BaseModel):
    vendor_name: Optional[str] = Field(description="Shop / vendor / company name as printed.")
    date: Optional[str] = Field(description="Invoice date in ISO format YYYY-MM-DD, or null if unreadable.")
    invoice_number: Optional[str] = Field(description="Invoice / memo / chalan / bill number as printed.")
    currency: Optional[str] = Field(description="ISO currency code, e.g. BDT or USD.")
    line_items: list[LineItem] = Field(description="Every purchased item row on the receipt, in order.")
    discount: Optional[float] = Field(description="Total discount amount as a positive number, null if none.")
    vat: Optional[float] = Field(description="Total VAT / tax amount as a number, null if none.")
    grand_total: Optional[float] = Field(
        description="Final payable total exactly as printed. Copy it, never calculate it."
    )
    unreadable_fields: list[str] = Field(
        description=(
            "Paths of fields that were blurry, cut off, ambiguous or guessed, e.g. "
            "'grand_total', 'date', 'line_items[2].unit_price'. Empty list if everything was clear."
        )
    )


class AIInvoice(InvoiceData):
    """What the AI returns. `date_text` lets our own code interpret the date; it is not stored."""

    date_text: Optional[str] = Field(
        description="The date characters exactly as printed, e.g. '23-12-26' or '১৫/১২/২৬'. Do not reorder or expand."
    )


Severity = Literal["error", "warning", "info"]
Status = Literal["verified", "needs_review"]


class ValidationIssue(BaseModel):
    row: Optional[int] = None
    field: Optional[str] = None
    severity: Severity
    message: str


class ValidationResult(BaseModel):
    status: Status
    items_total: float
    calculated_grand_total: float
    printed_grand_total: Optional[float] = None
    difference: Optional[float] = None
    issues: list[ValidationIssue] = []


class InvoiceRecord(BaseModel):
    id: str
    filename: str
    mime_type: str
    created_at: str
    source: Literal["ai", "demo"]
    status: Status
    data: InvoiceData
    validation: ValidationResult
    has_file: bool
    # Set when an earlier invoice in the same workspace looks like the same document
    duplicate_of: Optional[str] = None


class InvoiceSummary(BaseModel):
    id: str
    filename: str
    created_at: str
    source: Literal["ai", "demo"]
    status: Status
    vendor_name: Optional[str] = None
    date: Optional[str] = None
    currency: Optional[str] = None
    invoice_number: Optional[str] = None
    grand_total: Optional[float] = None


class ExtractResult(BaseModel):
    filename: str
    ok: bool
    error: Optional[str] = None
    error_code: Optional[str] = None
    invoice: Optional[InvoiceRecord] = None


class ExportRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=1000)
    format: Literal["xlsx", "csv"] = "xlsx"


class HealthResponse(BaseModel):
    status: str
    provider: str
    model: str
    ai_configured: bool
    mock_mode: bool
    access_code_required: bool
    max_file_size_mb: int
    max_files_per_request: int
