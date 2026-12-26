"""Demo / Mock mode: returns realistic sample extractions without calling any AI API.

The bundled sample receipts (frontend/public/samples) return exactly what is printed on them.
Any other file gets one of the samples, chosen from the file's bytes, so the same file always
produces the same result — Demo Mode never reads your own receipt. One sample deliberately contains math errors
and an unreadable cell so the discrepancy detector can be demonstrated.
"""
import asyncio
import hashlib

from ..schemas import InvoiceData, LineItem

SAMPLES: list[InvoiceData] = [
    InvoiceData(
        vendor_name="রহমান জেনারেল স্টোর",
        date="2026-12-14",
        invoice_number="1045",
        currency="BDT",
        line_items=[
            LineItem(name="মিনিকেট চাল (কেজি)", quantity=5, unit_price=72, subtotal=360),
            LineItem(name="মসুর ডাল (কেজি)", quantity=2, unit_price=135, subtotal=270),
            LineItem(name="সয়াবিন তেল ১ লি.", quantity=1, unit_price=185, subtotal=185),
            LineItem(name="চিনি (কেজি)", quantity=2, unit_price=130, subtotal=260),
        ],
        discount=25,
        vat=None,
        grand_total=1050,
        unreadable_fields=[],
    ),
    InvoiceData(
        vendor_name="Tech Bazar BD",
        date="2026-12-10",
        invoice_number="TB-INV-20931",
        currency="BDT",
        line_items=[
            LineItem(name="Wireless Silent Mouse", quantity=2, unit_price=1450, subtotal=2900),
            LineItem(name="USB-C to HDMI Adapter", quantity=1, unit_price=1850, subtotal=1850),
            LineItem(name="64GB Pen Drive", quantity=3, unit_price=690, subtotal=2170),
            LineItem(name="Keyboard (Bangla Layout)", quantity=1, unit_price=950, subtotal=950),
        ],
        discount=None,
        vat=393.5,
        grand_total=8300,
        unreadable_fields=["line_items[2].unit_price"],
    ),
    InvoiceData(
        vendor_name="ঢাকা ফেব্রিক্স অ্যান্ড টেইলার্স",
        date="2026-12-02",
        invoice_number="MEMO-2291",
        currency="BDT",
        line_items=[
            LineItem(name="সুতি থান কাপড় (গজ)", quantity=4, unit_price=220, subtotal=880),
            LineItem(name="Button set", quantity=2, unit_price=60, subtotal=120),
            LineItem(name="সেলাই চার্জ - পাঞ্জাবি", quantity=1, unit_price=650, subtotal=650),
        ],
        discount=None,
        vat=123.75,
        grand_total=1773.75,
        unreadable_fields=[],
    ),
]


# SHA-256 of the bundled sample receipts -> index in SAMPLES
SAMPLE_FILES = {
    "81b843c999f2404876d8f1185b7ca2674f8281e9d5bd797f3da9dec8710bdf92": 0,  # bengali-cash-memo.jpg
    "7c8f5eb751638f136476cdbaec062d68a22fdd01799a6e3276b30dda7f7181fb": 1,  # english-invoice.jpg
    "6d9057c79dbb013f2601311c7166e91de1e4f241570127ed359d85488db7f3f4": 2,  # mixed-tailor-memo.jpg
}


async def mock_extract(content: bytes) -> InvoiceData:
    await asyncio.sleep(0.6)  # simulate network latency so the UI loading state is visible
    digest = hashlib.sha256(content).hexdigest()
    index = SAMPLE_FILES.get(digest, int(digest, 16) % len(SAMPLES))
    return SAMPLES[index].model_copy(deep=True)
