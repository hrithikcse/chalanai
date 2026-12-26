"""Invoice history CRUD + re-validation after manual edits."""
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import FileResponse

from .. import database
from ..config import get_settings
from ..schemas import InvoiceData, InvoiceRecord, InvoiceSummary, ValidationResult
from ..security import Owner
from ..services.validator import validate_invoice

router = APIRouter(tags=["invoices"])


@router.post("/validate", response_model=ValidationResult)
def validate(data: InvoiceData) -> ValidationResult:
    """Validate arbitrary invoice data without saving it."""
    return validate_invoice(data, get_settings().total_tolerance)


@router.get("/invoices", response_model=list[InvoiceSummary])
def list_invoices(
    owner: Owner,
    q: Optional[str] = Query(None, description="Search vendor, invoice number or filename"),
    date_from: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    date_to: Optional[str] = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    status: Optional[Literal["verified", "needs_review"]] = None,
    limit: int = Query(200, ge=1, le=1000),
) -> list[InvoiceSummary]:
    return database.list_invoices(owner, q=q, date_from=date_from, date_to=date_to, status=status, limit=limit)


@router.get("/invoices/{invoice_id}", response_model=InvoiceRecord)
def get_invoice(invoice_id: str, owner: Owner) -> InvoiceRecord:
    record = database.get_invoice(invoice_id, owner)
    if not record:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    return record


@router.put("/invoices/{invoice_id}", response_model=InvoiceRecord)
def update_invoice(invoice_id: str, data: InvoiceData, owner: Owner) -> InvoiceRecord:
    """Save user edits and re-run validation."""
    validation = validate_invoice(data, get_settings().total_tolerance)
    record = database.update_invoice(invoice_id, owner, data, validation)
    if not record:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    return record


@router.get("/invoices/{invoice_id}/file")
def get_invoice_file(invoice_id: str, owner: Owner) -> FileResponse:
    info = database.get_file_info(invoice_id, owner)
    if not info or not Path(info[0]).exists():
        raise HTTPException(status_code=404, detail="Original file is no longer available.")
    path, mime_type, _ = info
    return FileResponse(path, media_type=mime_type, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.delete("/invoices/{invoice_id}", status_code=204)
def delete_invoice(invoice_id: str, owner: Owner) -> Response:
    deleted, file_path = database.delete_invoice(invoice_id, owner)
    if not deleted:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    if file_path:
        Path(file_path).unlink(missing_ok=True)
    return Response(status_code=204)
