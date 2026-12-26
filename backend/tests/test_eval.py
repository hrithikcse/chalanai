from app.schemas import InvoiceData
from app.services.mock_engine import SAMPLES
from eval.metrics import score_receipt
from eval.run import receipts, report

def test_labels_round_trip_and_only_receipts_are_listed(tmp_path):
    (tmp_path / "a.jpg").write_bytes(b"x")
    (tmp_path / "RESULTS.md").write_text("x")
    label = tmp_path / "a.json"
    label.write_text(SAMPLES[0].model_dump_json(), encoding="utf-8")
    assert receipts(tmp_path) == [tmp_path / "a.jpg"]
    assert InvoiceData.model_validate_json(label.read_text(encoding="utf-8")) == SAMPLES[0]


def test_perfect_extraction():
    score = score_receipt(SAMPLES[0], SAMPLES[0])
    assert score.correct == score.total and not score.wrong_numbers


def test_missing_row_does_not_shift_later_rows():
    actual = SAMPLES[0].model_copy(deep=True)
    del actual.line_items[1]
    score = score_receipt(SAMPLES[0], actual)
    assert score.correct["item_subtotal"] == 3 and score.total["item_subtotal"] == 4


def test_silent_error_means_wrong_but_verified():
    actual = SAMPLES[0].model_copy(deep=True)
    actual.line_items[0].quantity, actual.line_items[0].unit_price = 72, 5  # swapped: math still works
    score = score_receipt(SAMPLES[0], actual)
    assert score.silent_error
    assert "Silent errors" in report({"a.jpg": score}, {}, "m")


def test_report_shows_expected_and_actual_values():
    actual = SAMPLES[0].model_copy(deep=True)
    actual.date, actual.line_items[0].subtotal = "2026-12-04", 390
    text = report({"a.jpg": score_receipt(SAMPLES[0], actual)}, {}, "m")
    assert "date: 2026-12-14 -> 2026-12-04" in text and "row 1 subtotal: 360 -> 390" in text


def test_wrong_date_on_a_verified_receipt_is_a_silent_error():
    actual = SAMPLES[0].model_copy(update={"date": "2023-12-14"})
    assert score_receipt(SAMPLES[0], actual).silent_error
