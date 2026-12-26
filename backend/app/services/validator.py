"""Business-logic validator: checks the receipt's math and flags unreadable fields.

Rules
-----
* Row check:   quantity * unit_price must equal the printed subtotal.
* Rounding:    the tolerance only applies when the calculated amount has a fraction (2.5 x 73 = 182.50
               printed as 183). Whole numbers must match exactly, so 3 x 1 = 2 is an error.
* Items total: sum of line amounts (printed subtotal, or qty * price if the subtotal is missing).
* Grand total: items_total - discount + vat must equal the printed grand total.
* Any field the AI marked as unreadable becomes a warning on that exact cell.

Severity
--------
error   -> math does not add up / critical value missing   -> "Needs Review"
warning -> unreadable or unverifiable value                -> "Needs Review"
info    -> nice-to-have field missing (e.g. invoice no.)   -> does not block "Verified"
"""
import re
from datetime import date as date_cls, datetime, timedelta, timezone

from ..schemas import InvoiceData, ValidationIssue, ValidationResult

FIELD_PATH = re.compile(r"^line_items\[(\d+)\](?:\.(\w+))?$")
FIELD_LABELS = {
    "vendor_name": "Vendor name",
    "date": "Date",
    "invoice_number": "Invoice number",
    "currency": "Currency",
    "discount": "Discount",
    "vat": "VAT",
    "grand_total": "Grand total",
    "name": "Item name",
    "quantity": "Quantity",
    "unit_price": "Unit price",
    "subtotal": "Subtotal",
}


CENT = 0.011  # float-safe one-paisa allowance
OLDEST_PLAUSIBLE_YEAR = 2000


def amounts_match(calculated: float, printed: float, tolerance: float) -> bool:
    """Equal, allowing for cash rounding only when there was a fraction to round."""
    has_fraction = abs(calculated - round(calculated)) > CENT
    return abs(calculated - printed) <= (max(tolerance, CENT) if has_fraction else CENT)


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _is_valid_iso_date(value: str) -> bool:
    try:
        date_cls.fromisoformat(value)
        return True
    except ValueError:
        return False


def row_check(quantity, unit_price, subtotal, tolerance: float) -> str:
    """Return 'ok', 'mismatch' or 'unverifiable' for a single line item."""
    if quantity is None or unit_price is None or subtotal is None:
        return "unverifiable"
    return "ok" if amounts_match(quantity * unit_price, subtotal, tolerance) else "mismatch"


def validate_invoice(data: InvoiceData, tolerance: float = 1.0) -> ValidationResult:
    issues: list[ValidationIssue] = []
    items_total = 0.0

    # ---- Header fields -------------------------------------------------
    if not (data.vendor_name or "").strip():
        issues.append(ValidationIssue(field="vendor_name", severity="info", message="Vendor name is missing."))
    if not (data.invoice_number or "").strip():
        issues.append(
            ValidationIssue(field="invoice_number", severity="info", message="Invoice / memo number is missing.")
        )
    if not data.date:
        issues.append(ValidationIssue(field="date", severity="info", message="Invoice date is missing."))
    elif not _is_valid_iso_date(data.date):
        issues.append(
            ValidationIssue(
                field="date", severity="warning", message=f"Date '{data.date}' is not a valid YYYY-MM-DD date."
            )
        )
    else:
        parsed = date_cls.fromisoformat(data.date)
        today = (datetime.now(timezone.utc) + timedelta(hours=6)).date()  # Bangladesh time
        if parsed > today or parsed.year < OLDEST_PLAUSIBLE_YEAR:
            reason = "is in the future" if parsed > today else "looks too old"
            issues.append(
                ValidationIssue(field="date", severity="warning", message=f"Date {data.date} {reason} — please check.")
            )

    # ---- Line items ----------------------------------------------------
    if not data.line_items:
        issues.append(ValidationIssue(severity="error", message="No line items were found on this receipt."))

    for index, item in enumerate(data.line_items):
        q, p, s = item.quantity, item.unit_price, item.subtotal
        label = f"Row {index + 1}"

        if not (item.name or "").strip():
            issues.append(
                ValidationIssue(row=index, field="name", severity="warning", message=f"{label}: item name is missing.")
            )
        for field_name, value in (("quantity", q), ("unit_price", p), ("subtotal", s)):
            if value is not None and value < 0:
                issues.append(
                    ValidationIssue(
                        row=index,
                        field=field_name,
                        severity="warning",
                        message=f"{label}: {FIELD_LABELS[field_name].lower()} is negative.",
                    )
                )

        if q is not None and p is not None:
            calculated = q * p
            if s is not None:
                if not amounts_match(calculated, s, tolerance):
                    issues.append(
                        ValidationIssue(
                            row=index,
                            field="subtotal",
                            severity="error",
                            message=(
                                f"{label}: {q:g} × {_money(p)} = {_money(calculated)}, "
                                f"but the receipt shows {_money(s)}."
                            ),
                        )
                    )
                items_total += s
            else:
                issues.append(
                    ValidationIssue(
                        row=index,
                        field="subtotal",
                        severity="warning",
                        message=f"{label}: subtotal missing — using qty × price ({_money(calculated)}).",
                    )
                )
                items_total += calculated
        elif s is not None:
            missing = "quantity" if q is None else "unit_price"
            issues.append(
                ValidationIssue(
                    row=index,
                    field=missing,
                    severity="warning",
                    message=f"{label}: {FIELD_LABELS[missing].lower()} is unreadable — row cannot be verified.",
                )
            )
            items_total += s
        else:
            issues.append(
                ValidationIssue(
                    row=index, field="subtotal", severity="error", message=f"{label}: no readable amount."
                )
            )

    # ---- Totals --------------------------------------------------------
    discount = abs(data.discount or 0.0)
    vat = data.vat or 0.0
    calculated_grand = items_total - discount + vat
    printed = data.grand_total
    difference = None

    if printed is None:
        issues.append(
            ValidationIssue(field="grand_total", severity="error", message="Grand total is missing or unreadable.")
        )
    else:
        difference = round(printed - calculated_grand, 2)
        if not amounts_match(calculated_grand, printed, tolerance):
            vat_inclusive = vat and amounts_match(items_total - discount, printed, tolerance)
            if vat_inclusive:
                issues.append(
                    ValidationIssue(
                        field="vat",
                        severity="warning",
                        message=(
                            "Printed total matches items minus discount without VAT — prices may already "
                            "include VAT. Please confirm."
                        ),
                    )
                )
            else:
                issues.append(
                    ValidationIssue(
                        field="grand_total",
                        severity="error",
                        message=(
                            f"Printed total {_money(printed)} ≠ calculated {_money(calculated_grand)} "
                            f"(difference {difference:+,.2f})."
                        ),
                    )
                )

    # ---- AI-flagged unreadable fields ----------------------------------
    for path in data.unreadable_fields:
        path = path.strip()
        if not path:
            continue
        if path == "document":
            issues.append(ValidationIssue(severity="error", message="This does not look like a receipt or invoice."))
            continue
        if path == "blank_form":
            issues.append(
                ValidationIssue(
                    field=path,
                    severity="warning",
                    message="No total, date or memo number was found. This looks like a form nobody has filled in, "
                    "so the numbers in the rows may not be prices.",
                )
            )
            continue
        if path == "bengali_digits":
            issues.append(
                ValidationIssue(
                    field=path,
                    severity="warning",
                    message="Bengali receipt: the AI often confuses digits such as ৪/৮, ১/৯ and ৩/৭. "
                    "Compare the names, amounts, date and memo number with the receipt once.",
                )
            )
            continue
        if path == "not_double_checked":
            issues.append(
                ValidationIssue(
                    field=path,
                    severity="warning",
                    message="The second AI read was not possible (service busy or daily limit). "
                    "Compare the numbers, date and memo number with the receipt.",
                )
            )
            continue
        if path == "line_items":
            issues.append(
                ValidationIssue(severity="warning", message="A second read found more rows. Check for missing items.", field=path)
            )
            continue
        if path == "photo_quality":
            issues.append(
                ValidationIssue(
                    field=path,
                    severity="warning",
                    message="The photo is dark, blurry or small, so numbers may be wrong even if the math adds up. "
                    "Compare every number with the receipt, or take a clearer photo.",
                )
            )
            continue
        match = FIELD_PATH.match(path)
        if match:
            row = int(match.group(1))
            if row >= len(data.line_items):
                continue  # the model pointed at a row that does not exist
            field_name = match.group(2) or "name"
            if getattr(data.line_items[row], field_name, None) is None and any(
                i.row == row and i.field == field_name for i in issues
            ):
                continue  # already reported as missing
            issues.append(
                ValidationIssue(
                    row=row,
                    field=field_name,
                    severity="warning",
                    message=f"Row {row + 1}: {FIELD_LABELS.get(field_name, field_name).lower()} is uncertain — please check it against the receipt.",
                )
            )
        else:
            missing = [i for i in issues if i.row is None and i.field == path and getattr(data, path, None) is None]
            if any(i.severity != "info" for i in missing):
                continue  # already reported as missing
            issues = [i for i in issues if i not in missing]  # "missing" + "uncertain" would say the same thing twice
            issues.append(
                ValidationIssue(
                    field=path,
                    severity="warning",
                    message=f"{FIELD_LABELS.get(path, path)} is uncertain — please check it against the receipt.",
                )
            )

    blocking = any(i.severity in ("error", "warning") for i in issues)
    return ValidationResult(
        status="needs_review" if blocking else "verified",
        items_total=round(items_total, 2),
        calculated_grand_total=round(calculated_grand, 2),
        printed_grand_total=printed,
        difference=difference,
        issues=issues,
    )
