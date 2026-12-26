"""Scoring for the extraction benchmark. Pure functions, no AI calls."""
import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Optional

from app.schemas import InvoiceData, LineItem
from app.services.pipeline import BENGALI, WESTERN_DIGITS
from app.services.validator import validate_invoice

HEADER_TEXT = ("vendor_name", "invoice_number")
HEADER_EXACT = ("date",)
HEADER_NUMBER = ("discount", "vat", "grand_total")
ITEM_NUMBER = ("quantity", "unit_price", "subtotal")
FIELDS = (
    *HEADER_TEXT, *HEADER_EXACT, *HEADER_NUMBER, "item_name", *(f"item_{f}" for f in ITEM_NUMBER),
)
NAME_SIMILARITY = 0.85


def normalize(text: Optional[str]) -> str:
    text = unicodedata.normalize("NFC", text or "").casefold().translate(WESTERN_DIGITS)
    return re.sub(r"\s+", " ", text).strip()


def same_number(expected: Optional[float], actual: Optional[float], none_is_zero: bool = False) -> bool:
    if none_is_zero:
        expected, actual = expected or 0.0, actual or 0.0
    if expected is None or actual is None:
        return expected is actual
    return abs(expected - actual) < 0.011


def similarity(expected: Optional[str], actual: Optional[str]) -> float:
    a, b = normalize(expected), normalize(actual)
    return 1.0 if a == b else SequenceMatcher(None, a, b).ratio()


def row_score(expected: LineItem, actual: LineItem) -> float:
    numbers = sum(same_number(getattr(expected, f), getattr(actual, f)) for f in ITEM_NUMBER)
    return numbers + similarity(expected.name, actual.name)


def align_rows(expected: list[LineItem], actual: list[LineItem]) -> list[tuple[Optional[int], Optional[int]]]:
    """Order-preserving best alignment, so one missed row does not make every later row look wrong."""
    n, m = len(expected), len(actual)
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            best[i][j] = max(
                best[i + 1][j + 1] + row_score(expected[i], actual[j]), best[i + 1][j], best[i][j + 1]
            )
    pairs: list[tuple[Optional[int], Optional[int]]] = []
    i = j = 0
    while i < n and j < m:
        if best[i][j] == best[i + 1][j + 1] + row_score(expected[i], actual[j]):
            pairs.append((i, j))
            i, j = i + 1, j + 1
        elif best[i][j] == best[i + 1][j]:
            pairs.append((i, None))
            i += 1
        else:
            pairs.append((None, j))
            j += 1
    pairs += [(k, None) for k in range(i, n)] + [(None, k) for k in range(j, m)]
    return pairs


def show(value: object) -> str:
    return "(empty)" if value is None else f"{value:g}" if isinstance(value, float) else str(value)


@dataclass
class ReceiptScore:
    correct: dict[str, int] = field(default_factory=lambda: dict.fromkeys(FIELDS, 0))
    total: dict[str, int] = field(default_factory=lambda: dict.fromkeys(FIELDS, 0))
    extra_rows: int = 0
    wrong_numbers: list[str] = field(default_factory=list)
    details: list[str] = field(default_factory=list)  # "field: expected -> got", for every field
    status: str = "needs_review"
    status_without_bengali_rule: str = "needs_review"

    @property
    def silent_error(self) -> bool:
        """The dangerous case: any field is wrong, yet the app says Verified."""
        return bool(self.details) and self.status == "verified"

    @property
    def undetected(self) -> bool:
        """Wrong, and only stopped because every Bengali receipt needs confirmation. Shows what the checks miss."""
        return bool(self.details) and self.status_without_bengali_rule == "verified"

    def add(self, name: str, ok: bool, label: str, want: object, got: object) -> None:
        self.total[name] += 1
        self.correct[name] += ok
        if not ok:
            self.details.append(f"{label}: {show(want)} -> {show(got)}")


def score_receipt(expected: InvoiceData, actual: InvoiceData, tolerance: float = 1.0) -> ReceiptScore:
    unmarked = actual.model_copy(update={"unreadable_fields": [f for f in actual.unreadable_fields if f != BENGALI]})
    score = ReceiptScore(
        status=validate_invoice(actual, tolerance).status,
        status_without_bengali_rule=validate_invoice(unmarked, tolerance).status,
    )

    for name in HEADER_TEXT:
        want, got = getattr(expected, name), getattr(actual, name)
        score.add(name, similarity(want, got) >= NAME_SIMILARITY if name == "vendor_name" else normalize(want) == normalize(got), name, want, got)
    for name in HEADER_EXACT:
        want, got = getattr(expected, name), getattr(actual, name)
        score.add(name, want == got, name, want, got)
    for name in HEADER_NUMBER:
        ok = same_number(getattr(expected, name), getattr(actual, name), none_is_zero=name != "grand_total")
        score.add(name, ok, name, getattr(expected, name), getattr(actual, name))
        if not ok:
            score.wrong_numbers.append(name)

    for i, j in align_rows(expected.line_items, actual.line_items):
        if i is None:
            score.extra_rows += 1
            score.wrong_numbers.append(f"extra row {j + 1}")
            score.details.append(f"extra row: {show(actual.line_items[j].name)}")
            continue
        want = expected.line_items[i]
        got = actual.line_items[j] if j is not None else None
        ok = got is not None and similarity(want.name, got.name) >= NAME_SIMILARITY
        score.add("item_name", ok, f"row {i + 1} name", want.name, got.name if got else None)
        for f in ITEM_NUMBER:
            ok = got is not None and same_number(getattr(want, f), getattr(got, f))
            score.add(f"item_{f}", ok, f"row {i + 1} {f}", getattr(want, f), getattr(got, f) if got else None)
            if not ok:
                score.wrong_numbers.append(f"row {i + 1} {f}")
    return score
