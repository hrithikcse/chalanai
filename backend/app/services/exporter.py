"""Excel (.xlsx) and CSV export using pandas + openpyxl."""
import io
from datetime import date

import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from ..schemas import InvoiceRecord
from .validator import row_check

SUMMARY_COLUMNS = [
    "File", "Vendor", "Invoice Date", "Invoice No", "Currency", "Items Total (calc)", "Discount", "VAT",
    "Printed Grand Total", "Calculated Grand Total", "Difference", "Status", "Issues", "Processed At",
]
ITEM_COLUMNS = [
    "Invoice No", "Vendor", "Invoice Date", "#", "Item", "Qty", "Unit Price", "Subtotal (printed)",
    "Qty × Price", "Row Check", "Invoice Status",
]
CSV_COLUMNS = ITEM_COLUMNS + ["Discount", "VAT", "Printed Grand Total", "File"]

SUMMARY_MONEY = ["Items Total (calc)", "Discount", "VAT", "Printed Grand Total", "Calculated Grand Total", "Difference"]
ITEM_MONEY = ["Unit Price", "Subtotal (printed)", "Qty × Price"]

HEADER_FILL = PatternFill("solid", fgColor="0F172A")
RED_FILL = PatternFill("solid", fgColor="FEE2E2")
AMBER_FILL = PatternFill("solid", fgColor="FEF3C7")
GREEN_FONT = Font(color="15803D", bold=True)
RED_FONT = Font(color="B91C1C", bold=True)
AMBER_FONT = Font(color="B45309", bold=True)
THIN = Side(style="thin", color="E2E8F0")


FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value):
    """Neutralise CSV formula injection: text read from a receipt must never run in Excel."""
    return "'" + value if isinstance(value, str) and value.startswith(FORMULA_START) else value


def _status_label(status: str) -> str:
    return "Verified" if status == "verified" else "Needs Review"


def export_filename(fmt: str) -> str:
    return f"ChalanAI_Export_{date.today().isoformat()}.{fmt}"


def _summary_rows(records: list[InvoiceRecord]) -> list[dict]:
    rows = []
    for r in records:
        d, v = r.data, r.validation
        rows.append({
            "File": r.filename,
            "Vendor": d.vendor_name,
            "Invoice Date": d.date,
            "Invoice No": d.invoice_number,
            "Currency": d.currency or "BDT",
            "Items Total (calc)": v.items_total,
            "Discount": d.discount,
            "VAT": d.vat,
            "Printed Grand Total": d.grand_total,
            "Calculated Grand Total": v.calculated_grand_total,
            "Difference": v.difference,
            "Status": _status_label(v.status),
            "Issues": "; ".join(i.message for i in v.issues if i.severity != "info"),
            "Processed At": r.created_at,
        })
    return rows


def _item_rows(records: list[InvoiceRecord], tolerance: float) -> list[dict]:
    rows = []
    for r in records:
        d = r.data
        for index, item in enumerate(d.line_items):
            check = row_check(item.quantity, item.unit_price, item.subtotal, tolerance)
            calc = (
                round(item.quantity * item.unit_price, 2)
                if item.quantity is not None and item.unit_price is not None
                else None
            )
            rows.append({
                "Invoice No": d.invoice_number,
                "Vendor": d.vendor_name,
                "Invoice Date": d.date,
                "#": index + 1,
                "Item": item.name,
                "Qty": item.quantity,
                "Unit Price": item.unit_price,
                "Subtotal (printed)": item.subtotal,
                "Qty × Price": calc,
                "Row Check": {"ok": "OK", "mismatch": "Mismatch", "unverifiable": "Unverifiable"}[check],
                "Invoice Status": _status_label(r.validation.status),
                "Discount": d.discount,
                "VAT": d.vat,
                "Printed Grand Total": d.grand_total,
                "File": r.filename,
            })
    return rows


def _style_sheet(ws: Worksheet, money_headers: list[str], flag_header: str, bad: set[str], warn: set[str], good: set[str]) -> None:
    headers = [cell.value for cell in ws[1]]
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "A2"
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions

    money_idx = [headers.index(h) + 1 for h in money_headers if h in headers]
    flag_idx = headers.index(flag_header) + 1 if flag_header in headers else None

    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        for cell in row:
            if cell.data_type == "f":  # text starting with "=" must stay text
                cell.data_type = "s"
            cell.border = Border(bottom=THIN)
            long_text = isinstance(cell.value, str) and len(cell.value) > 40
            cell.alignment = Alignment(vertical="top", wrap_text=long_text)
        for idx in money_idx:
            row[idx - 1].number_format = "#,##0.00"
        if flag_idx:
            flag_cell = row[flag_idx - 1]
            value = str(flag_cell.value or "")
            if value in bad:
                for cell in row:
                    cell.fill = RED_FILL
                flag_cell.font = RED_FONT
            elif value in warn:
                for cell in row:
                    cell.fill = AMBER_FILL
                flag_cell.font = AMBER_FONT
            elif value in good:
                flag_cell.font = GREEN_FONT

    for col_idx, header in enumerate(headers, start=1):
        values = [str(header or "")] + [str(c.value) for c in ws[get_column_letter(col_idx)][1:] if c.value is not None]
        width = min(max(len(v) for v in values) + 3, 55)
        ws.column_dimensions[get_column_letter(col_idx)].width = max(width, 10)


def build_xlsx(records: list[InvoiceRecord], tolerance: float = 1.0) -> bytes:
    summary_df = pd.DataFrame(_summary_rows(records), columns=SUMMARY_COLUMNS)
    items_df = pd.DataFrame(_item_rows(records, tolerance), columns=CSV_COLUMNS)[ITEM_COLUMNS]

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Summary", index=False)
        items_df.to_excel(writer, sheet_name="Line Items", index=False)
        book = writer.book
        _style_sheet(book["Summary"], SUMMARY_MONEY, "Status", {"Needs Review"}, set(), {"Verified"})
        _style_sheet(book["Line Items"], ITEM_MONEY, "Row Check", {"Mismatch"}, {"Unverifiable"}, {"OK"})
    return buffer.getvalue()


def build_csv(records: list[InvoiceRecord], tolerance: float = 1.0) -> bytes:
    df = pd.DataFrame(_item_rows(records, tolerance), columns=CSV_COLUMNS)
    df = df.map(_csv_safe)
    # utf-8-sig adds a BOM so Excel shows Bengali text correctly
    return df.to_csv(index=False).encode("utf-8-sig")
