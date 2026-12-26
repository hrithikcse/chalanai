"""Photo check + AI extraction + a second read when the first cannot be trusted."""
import asyncio
import logging
import re
import unicodedata
from difflib import SequenceMatcher
from typing import Awaitable, Callable, Optional

from ..config import get_settings
from ..schemas import InvoiceData
from .ai_engine import WESTERN_DIGITS, extract_invoice
from .errors import ExtractionError
from .photo_quality import enhance, photo_problems
from .validator import validate_invoice

logger = logging.getLogger("chalanai")

NOT_DOUBLE_CHECKED = "not_double_checked"  # same idea: the second read was not possible
BENGALI = "bengali_digits"  # same idea: a Bengali receipt that nobody has compared with the paper yet
BLANK_FORM = "blank_form"  # rows but no total, date or memo number
PHOTO_QUALITY = "photo_quality"  # marker in unreadable_fields; cleared when the user confirms the numbers
TOTAL_FIELDS = ("discount", "vat", "grand_total")
ITEM_FIELDS = ("quantity", "unit_price", "subtotal")
HEADER_FIELDS = ("date", "invoice_number")
# A Bengali letter touching a digit ("3ঢ়91") is a misread digit, not a memo number
GARBLED_NUMBER = re.compile(r"[0-9][\u0985-\u09df]|[\u0985-\u09df][0-9]")


def differs(a: Optional[float], b: Optional[float]) -> bool:
    if a is None or b is None:
        return a is not b
    return abs(a - b) > 0.011


def same_text(a: Optional[str], b: Optional[str]) -> bool:
    """Names may differ by a letter or a space between two reads; a different word is a disagreement."""
    a, b = (" ".join(unicodedata.normalize("NFC", s or "").casefold().split()) for s in (a, b))
    return a == b or SequenceMatcher(None, a, b).ratio() >= 0.8


def disagreements(first: InvoiceData, second: InvoiceData) -> list[str]:
    """Cells that two independent reads did not agree on."""
    paths = [
        f
        for f in HEADER_FIELDS
        if (getattr(first, f) or "").translate(WESTERN_DIGITS) != (getattr(second, f) or "").translate(WESTERN_DIGITS)
    ]
    if not same_text(first.vendor_name, second.vendor_name):
        paths.append("vendor_name")
    paths += [f for f in TOTAL_FIELDS if differs(getattr(first, f), getattr(second, f))]
    for index, item in enumerate(first.line_items):
        other = second.line_items[index] if index < len(second.line_items) else None
        if other is None or not same_text(item.name, other.name):
            paths.append(f"line_items[{index}].name")
        paths += [
            f"line_items[{index}].{f}"
            for f in ITEM_FIELDS
            if other is None or differs(getattr(item, f), getattr(other, f))
        ]
    if len(second.line_items) > len(first.line_items):
        paths.append("line_items")
    return paths


def is_bengali(data: InvoiceData) -> bool:
    text = " ".join(filter(None, [data.vendor_name, *(i.name for i in data.line_items)]))
    return any("\u0980" <= ch <= "\u09ff" for ch in text)


def is_not_a_receipt(data: InvoiceData) -> bool:
    """A list without a seller, a memo number or a single amount. (A price-less delivery chalan still has a seller.)"""
    amounts = [data.grand_total, *(v for i in data.line_items for v in (i.unit_price, i.subtotal))]
    return not data.vendor_name and not data.invoice_number and all(v is None for v in amounts)


def math_fails(data: InvoiceData) -> bool:
    if data.grand_total is None or not data.line_items:
        return False  # nothing to compare with; the validator already reports it
    issues = validate_invoice(data, get_settings().total_tolerance).issues
    return any(i.severity == "error" and i.field in ("subtotal", "grand_total") for i in issues)


async def second_read(content: bytes, mime_type: str) -> InvoiceData:
    """Independent second opinion, from the check model when one is set and reachable."""
    settings = get_settings()
    check_model = settings.gemini_check_model.strip() if settings.provider == "gemini" else ""
    if check_model and check_model != settings.gemini_model:
        try:
            return await extract_invoice(content, mime_type, check_model)
        except ExtractionError as exc:
            logger.warning("Check model %s failed (%s); using %s", check_model, exc.code, settings.gemini_model)
    return await extract_invoice(content, mime_type)


async def extract_checked(
    content: bytes, mime_type: str, reserve_call: Optional[Callable[[], Awaitable[bool]]] = None
) -> InvoiceData:
    """Read a receipt twice and flag every cell the two reads disagree on, so a person sees where to look.

    Arithmetic only protects amounts. A misread date or memo number, or a wrong amount that happens to add up,
    is caught by the second read. If the math fails and both reads agree, the mistake is most likely on the paper.
    """
    is_pdf = mime_type == "application/pdf"
    problems = [] if is_pdf else await asyncio.to_thread(photo_problems, content)
    enhanced = (content, mime_type) if is_pdf else (await asyncio.to_thread(enhance, content), "image/jpeg")
    first_input, second_input = (enhanced, (content, mime_type)) if problems else ((content, mime_type), enhanced)

    data = await extract_invoice(*first_input)
    flagged = [PHOTO_QUALITY] if problems else []
    if not is_not_a_receipt(data) and (get_settings().double_check == "always" or problems or math_fails(data)):
        second = None
        try:
            if reserve_call is None or await reserve_call():
                second = await second_read(*second_input)
        except ExtractionError as exc:
            logger.warning("Second read failed (%s); keeping the first one", exc.code)
        if second is None:
            flagged.append(NOT_DOUBLE_CHECKED)
        else:
            flagged += disagreements(data, second)
            # Prefer the read whose rows AND printed total all agree. Changed cells stay flagged for a person.
            if (
                math_fails(data)
                and len(second.line_items) == len(data.line_items)
                and second.grand_total is not None
                and not math_fails(second)
            ):
                data = second
    data.unreadable_fields = list(dict.fromkeys([*flagged, *data.unreadable_fields]))

    if is_not_a_receipt(data):
        data.line_items, data.date, data.unreadable_fields = [], None, ["document"]
    elif data.line_items and data.grand_total is None and not data.date and not data.invoice_number:
        data.unreadable_fields.append(BLANK_FORM)
    if data.line_items and get_settings().confirm_bengali and is_bengali(data):
        data.unreadable_fields.append(BENGALI)
    if data.invoice_number:
        data.invoice_number = data.invoice_number.translate(WESTERN_DIGITS)
        if GARBLED_NUMBER.search(data.invoice_number) and "invoice_number" not in data.unreadable_fields:
            data.unreadable_fields.append("invoice_number")
    return data
