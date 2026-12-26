import asyncio

import pytest

from app.config import get_settings
from app.schemas import InvoiceData
from app.services import pipeline
from app.services.errors import ExtractionError
from app.services.photo_quality import enhance, photo_problems
from app.services.validator import validate_invoice

from receipts import DARK, ENGLISH, GOOD, SAMPLE_DIR, WRONG_MATH, Receipt

TRUTH = DARK.truth


def guess() -> InvoiceData:
    """The kind of answer Gemini gave for a dark photo: wrong, but 5 x 45 = 225 is consistent."""
    data = TRUTH.model_copy(deep=True)
    data.line_items[0].unit_price, data.line_items[0].subtotal = 45, 225
    data.grand_total = 915  # consistent too, so the math check alone sees nothing wrong
    return data


@pytest.fixture(autouse=True)
def isolated(settings, monkeypatch):
    """Never read the developer's own .env. The Bengali rule is off here so the other checks can be tested alone."""
    monkeypatch.setenv("CONFIRM_BENGALI", "false")
    get_settings.cache_clear()


@pytest.fixture
def auto(monkeypatch):
    monkeypatch.setenv("DOUBLE_CHECK", "auto")
    get_settings.cache_clear()


@pytest.fixture
def reads(monkeypatch):
    def install(*results):
        queue, calls = list(results), []

        async def fake(content, mime, gemini_model=""):
            calls.append(gemini_model or mime)
            result = queue.pop(0)
            if isinstance(result, Exception):
                raise result
            return result.model_copy(deep=True)

        monkeypatch.setattr(pipeline, "extract_invoice", fake)
        return calls

    return install


def run(receipt: Receipt, **kw):
    return asyncio.run(pipeline.extract_checked(receipt.photo, "image/jpeg", **kw))


def test_only_the_bad_photo_is_flagged():
    assert set(photo_problems(DARK.photo)) == {"dark", "blurry"}
    samples = sorted(SAMPLE_DIR.glob("*.jpg"))
    assert samples and all(not photo_problems(p.read_bytes()) for p in samples)


def test_enhanced_photo_is_bright():
    assert "dark" not in photo_problems(enhance(DARK.photo))


def test_consistent_guess_on_a_bad_photo_is_not_verified(reads):
    assert validate_invoice(guess()).status == "verified"  # the hole this guard closes
    calls = reads(guess(), TRUTH)
    data = run(DARK)
    assert len(calls) == 2
    assert {"photo_quality", "line_items[0].unit_price", "line_items[0].subtotal", "grand_total"} == set(data.unreadable_fields)
    assert validate_invoice(data).status == "needs_review"


def test_same_wrong_answer_twice_is_still_flagged(reads):
    reads(guess(), guess())
    assert validate_invoice(run(DARK)).status == "needs_review"


def test_second_read_is_optional(reads):
    reads(TRUTH, ExtractionError("x", "overloaded"))
    assert run(DARK).unreadable_fields == ["photo_quality", "not_double_checked"]

    async def no_quota():
        return False

    calls = reads(TRUTH)
    run(DARK, reserve_call=no_quota)
    assert len(calls) == 1


def test_auto_mode_reads_a_good_photo_once_and_memo_digits_are_western(reads, auto):
    data = TRUTH.model_copy(update={"invoice_number": "৮০৬৩"})
    calls = reads(data)
    result = run(GOOD)
    assert (len(calls), result.invoice_number, result.unreadable_fields) == (1, "8063", [])


def test_missing_and_flagged_cell_is_reported_once():
    data = TRUTH.model_copy(deep=True)
    data.line_items[0].unit_price, data.unreadable_fields = None, ["line_items[0].unit_price"]
    assert sum(i.field == "unit_price" for i in validate_invoice(data).issues) == 1


def label(receipt: Receipt) -> InvoiceData:
    return receipt.truth.model_copy(deep=True)


def test_failed_math_triggers_a_second_read_and_flags_the_cells(reads):
    truth, old_price = label(GOOD), label(GOOD)
    old_price.line_items[1].unit_price, old_price.line_items[1].subtotal = 450, 1350  # the crossed-out price
    calls = reads(old_price, truth)
    data = run(GOOD)
    assert len(calls) == 2
    assert data.line_items == truth.line_items
    assert set(data.unreadable_fields) == {"line_items[1].unit_price", "line_items[1].subtotal"}
    assert validate_invoice(data).status == "needs_review"


def test_receipts_own_mistake_is_kept_when_both_reads_agree(reads):
    reads(label(WRONG_MATH), label(WRONG_MATH))
    data = run(WRONG_MATH)
    assert data.line_items[2].subtotal == 2300 and data.unreadable_fields == []


def test_a_second_read_that_fixes_only_the_row_is_not_adopted(reads):
    fixed = label(WRONG_MATH)
    fixed.line_items[2].subtotal = 2200
    reads(label(WRONG_MATH), fixed)
    data = run(WRONG_MATH)
    assert data.line_items[2].subtotal == 2300 and data.unreadable_fields == ["line_items[2].subtotal"]


def test_shopping_list_is_not_a_receipt_but_a_priceless_chalan_is(reads, auto):
    truth = label(GOOD)
    items = [truth.line_items[0].model_copy(update={"unit_price": None, "subtotal": None})]
    blank = {"line_items": items, "grand_total": None, "invoice_number": None}
    reads(truth.model_copy(update=blank | {"vendor_name": None}))
    data = run(GOOD)
    assert (data.line_items, data.unreadable_fields) == ([], ["document"])
    reads(truth.model_copy(update=blank))
    assert len(run(GOOD).line_items) == 1


def test_garbled_memo_number_and_header_disagreements_are_flagged(reads, auto):
    reads(label(GOOD).model_copy(update={"invoice_number": "৩ঢ়৯১"}))
    assert run(GOOD).unreadable_fields == ["invoice_number"]
    reads(label(GOOD).model_copy(update={"invoice_number": "DP/২৬/0913"}))
    assert run(GOOD).unreadable_fields == []
    other = label(WRONG_MATH).model_copy(update={"date": "2026-02-08", "invoice_number": "৫৭৮"})
    reads(label(WRONG_MATH), other)
    assert run(WRONG_MATH).unreadable_fields == ["date", "invoice_number"]


def test_every_receipt_is_double_checked_by_default(reads):
    calls = reads(label(GOOD), label(GOOD))
    data = run(GOOD)
    assert len(calls) == 2 and data.unreadable_fields == []
    assert validate_invoice(data).status == "verified"


def test_misread_date_or_consistent_amount_is_no_longer_verified(reads):
    truth = label(GOOD)
    reads(truth.model_copy(update={"date": "2026-12-17"}), truth)
    assert validate_invoice(run(GOOD)).status == "needs_review"
    wrong = label(GOOD)  # row and total misread together, so the math still works
    wrong.line_items[2].unit_price, wrong.line_items[2].subtotal, wrong.grand_total = 130, 520, 4460
    assert validate_invoice(wrong).status == "verified"
    reads(wrong, truth)
    assert validate_invoice(run(GOOD)).status == "needs_review"


def test_missing_second_read_blocks_verified(reads):
    reads(label(GOOD), ExtractionError("x", "overloaded"))
    data = run(GOOD)
    assert data.unreadable_fields == ["not_double_checked"]
    assert validate_invoice(data).status == "needs_review"


def test_check_model_is_used_and_falls_back(reads, monkeypatch):
    monkeypatch.setenv("GEMINI_CHECK_MODEL", "other-model")
    get_settings.cache_clear()
    truth = label(GOOD)
    calls = reads(truth, truth)
    run(GOOD)
    assert calls == ["image/jpeg", "other-model"]
    calls = reads(truth, ExtractionError("x", "overloaded"), truth)
    assert run(GOOD).unreadable_fields == [] and len(calls) == 3


def test_rows_missed_by_the_first_read_are_reported(reads):
    short = label(GOOD)
    del short.line_items[2]
    short.grand_total = 3940
    reads(short, label(GOOD))
    assert "line_items" in run(GOOD).unreadable_fields


def test_bengali_receipt_needs_one_confirmation(reads, monkeypatch):
    monkeypatch.setenv("CONFIRM_BENGALI", "true")
    get_settings.cache_clear()
    reads(label(GOOD), label(GOOD))
    data = run(GOOD)
    assert data.unreadable_fields == ["bengali_digits"]
    assert validate_invoice(data).status == "needs_review"
    data.unreadable_fields = []  # what the "I checked these" button sends
    assert validate_invoice(data).status == "verified"

    reads(label(ENGLISH), label(ENGLISH))
    assert validate_invoice(run(ENGLISH)).status == "verified"


def test_benchmark_still_shows_what_the_checks_missed():
    from eval.metrics import score_receipt

    wrong = label(GOOD)
    wrong.invoice_number, wrong.unreadable_fields = "1188", ["bengali_digits"]
    score = score_receipt(label(GOOD), wrong)
    assert not score.silent_error and score.undetected


def test_unfilled_form_is_called_out(reads):
    form = label(GOOD).model_copy(update={"grand_total": None, "date": None, "invoice_number": None})
    reads(form, form)
    data = run(GOOD)
    assert "blank_form" in data.unreadable_fields
    assert any("nobody has filled in" in i.message for i in validate_invoice(data).issues)


def test_different_names_are_flagged_but_spelling_is_not(reads):
    other = label(WRONG_MATH)
    other.vendor_name = "নিউ আধুনিক আয়রন স্টোর"  # really happened: "মডার্ন" was translated
    other.line_items[0].name = "চিনি"
    other.line_items[1].name = "সিমেন্ট "
    reads(label(WRONG_MATH), other)
    assert set(run(WRONG_MATH).unreadable_fields) == {"vendor_name", "line_items[0].name"}


def test_missing_and_uncertain_header_is_reported_once():
    data = label(GOOD).model_copy(update={"date": None, "grand_total": None, "unreadable_fields": ["date", "grand_total"]})
    issues = validate_invoice(data).issues
    assert [i.severity for i in issues if i.field == "date"] == ["warning"]
    assert [i.severity for i in issues if i.field == "grand_total"] == ["error"]
