"""Receipts for the tests, built in code so the repository needs no test photos."""
import io
from pathlib import Path
from typing import NamedTuple

from PIL import Image, ImageEnhance, ImageFilter

from app.schemas import InvoiceData, LineItem
from app.services.mock_engine import SAMPLES

SAMPLE_DIR = Path(__file__).parents[2] / "frontend" / "public" / "samples"  # the website's demo receipts


class Receipt(NamedTuple):
    photo: bytes
    truth: InvoiceData


def invoice(vendor, number, items, total, **extra) -> InvoiceData:
    rows = [LineItem(name=n, quantity=q, unit_price=p, subtotal=s) for n, q, p, s in items]
    fields = dict(date="2026-12-11", currency="BDT", discount=None, vat=None, unreadable_fields=[]) | extra
    return InvoiceData(vendor_name=vendor, invoice_number=number, line_items=rows, grand_total=total, **fields)


def dark_and_blurry(photo: bytes) -> bytes:
    image = Image.open(io.BytesIO(photo)).convert("RGB").filter(ImageFilter.GaussianBlur(3))
    out = io.BytesIO()
    ImageEnhance.Brightness(image).enhance(0.45).save(out, "JPEG", quality=85)
    return out.getvalue()


CLEAR = (SAMPLE_DIR / "bengali-cash-memo.jpg").read_bytes()
GOOD = Receipt(
    CLEAR,
    invoice("বধূয়া বস্ত্রালয়", "1186", [("শাড়ি", 2, 1250, 2500), ("লুঙ্গি", 3, 480, 1440), ("গামছা", 4, 120, 480)], 4420),
)
WRONG_MATH = Receipt(
    CLEAR,
    invoice("নিউ মডার্ন আয়রন স্টোর", "572", [("রড", 25, 92, 2300), ("সিমেন্ট", 12, 530, 6360), ("বালু", 40, 55, 2300)], 10960),
)
ENGLISH = Receipt(CLEAR, invoice("DAILY BASKET", "DB-47731", [("RICE", 1, 425, 425), ("SUGAR", 2, 128, 256)], 681))
DARK = Receipt(dark_and_blurry(CLEAR), SAMPLES[0])
