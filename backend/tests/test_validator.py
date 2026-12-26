"""Run with:  pytest -q   (from the backend folder)"""
from app.schemas import InvoiceData, LineItem
from app.services.validator import validate_invoice


def make(items, grand, discount=None, vat=None, unreadable=None):
    return InvoiceData(
        vendor_name="Shop", date="2026-12-01", invoice_number="1", currency="BDT",
        line_items=[LineItem(name=n, quantity=q, unit_price=p, subtotal=s) for n, q, p, s in items],
        discount=discount, vat=vat, grand_total=grand, unreadable_fields=unreadable or [],
    )


def test_verified_receipt():
    result = validate_invoice(make([("চাল", 5, 72, 360), ("ডাল", 2, 135, 270)], 605, discount=25))
    assert result.status == "verified"
    assert result.calculated_grand_total == 605


def test_row_mismatch_is_error():
    result = validate_invoice(make([("Pen drive", 3, 690, 2170)], 2170))
    assert result.status == "needs_review"
    assert any(i.row == 0 and i.field == "subtotal" and i.severity == "error" for i in result.issues)


def test_grand_total_mismatch():
    result = validate_invoice(make([("A", 1, 100, 100)], 150))
    assert result.difference == 50
    assert any(i.field == "grand_total" for i in result.issues)


def test_unreadable_cell_flagged():
    result = validate_invoice(make([("A", 1, 100, 100)], 100, unreadable=["line_items[0].quantity"]))
    assert result.status == "needs_review"
    assert any(i.row == 0 and i.field == "quantity" for i in result.issues)


def test_whole_numbers_must_match_exactly():
    """3 x 1 = 2 used to pass because of a flat 1-taka tolerance."""
    assert validate_invoice(make([("A", 3, 1, 2)], 2)).status == "needs_review"
    assert validate_invoice(make([("A", 1, 100, 100)], 101)).status == "needs_review"


def test_cash_rounding_is_allowed_when_there_is_a_fraction():
    assert validate_invoice(make([("মাছ", 2.5, 73, 183)], 183)).status == "verified"
    assert validate_invoice(make([("A", 1, 333, 333)], 383, vat=49.95)).status == "verified"


def test_vat_inclusive_total_is_a_warning_not_an_error():
    result = validate_invoice(make([("A", 1, 115, 115)], 115, vat=15))
    assert [i.severity for i in result.issues] == ["warning"]


def test_implausible_dates_are_flagged():
    for bad in ("2062-12-01", "1026-12-01", "2026-13-01"):
        data = make([("A", 1, 5, 5)], 5)
        data.date = bad
        assert any(i.field == "date" and i.severity == "warning" for i in validate_invoice(data).issues), bad


def test_not_a_receipt_and_nonexistent_rows():
    result = validate_invoice(make([], None, unreadable=["document"]))
    assert any("does not look like a receipt" in i.message for i in result.issues)
    assert validate_invoice(make([("A", 1, 5, 5)], 5, unreadable=["line_items[9].name"])).status == "verified"
