"""Vision extraction via Google Gemini (google-genai SDK) or OpenAI, using structured JSON outputs."""
import asyncio
import base64
import json
import logging
import re
from datetime import date as date_cls
from functools import lru_cache
from typing import Optional

from pydantic import ValidationError

from ..config import Settings, get_settings
from ..schemas import AIInvoice, InvoiceData, LineItem
from .errors import ExtractionError, MalformedResponseError
from .file_utils import pdf_to_png_pages

logger = logging.getLogger("chalanai")
# Waits before each retry. 503 "high demand" fails fast and usually clears within seconds, so it gets several.
BUSY_DELAYS = (2.0, 6.0, 12.0)

EXTRACTION_PROMPT = """You are an expert accountant doing data entry for small businesses in Bangladesh.
Extract the data from this receipt / invoice / cash memo / chalan into the given JSON schema.

Rules:
1. The document may be in Bengali (বাংলা), English, or mixed. Keep item and vendor names exactly as printed.
   Do NOT translate them or replace a word with a synonym.
2. Convert Bengali digits (০১২৩৪৫৬৭৮৯) to Western digits in all numeric fields, the date and the invoice number.
   Look twice at digits that are easily confused: ৩/৬, ১/৯, ৪/৮, ৫/৬, ০/৫.
3. Numeric fields must be plain numbers: no currency symbols (৳, Tk, টাকা, $), no thousands separators.
4. `date` must be YYYY-MM-DD. Bangladeshi receipts usually print DD/MM/YYYY or DD-MM-YY. Use null if unreadable.
   The day comes first: 23-12-26 is 23 December 2026. Also copy the printed characters into `date_text`.
5. If a row shows only one amount of MONEY and no quantity, set quantity = 1 and unit_price = that amount.
   Read each column by its heading. Pack size, pieces per box/jar (বক্স/জার), weight or serial number is NOT a price.
   When the price or amount cell of a row is empty, use null. Never fill it from another column.
   On a pre-printed form that nobody has filled in, return empty line_items and null for everything not written.
6. Copy every number EXACTLY as printed. NEVER fix, recompute or "correct" the receipt's math —
   a separate validator checks the math, so wrong printed numbers must stay wrong.
   Read quantity, unit price and amount separately from the ink. Do NOT use one of them to work out another,
   and do not choose a value because it makes the math agree.
7. `grand_total` is the final payable amount printed on the receipt (Total / Net Total / সর্বমোট / মোট).
8. `discount` is a positive number; `vat` is the VAT / tax amount. Use null when not printed.
9. If a value is crossed out and rewritten, use only the new value. Ignore previous due, paid, change/return and advance lines — they are not line items.
10. `currency`: use "BDT" for Taka receipts unless another currency is clearly printed.
11. List in `unreadable_fields` every field you could not read with confidence, using paths like
    "grand_total", "date", "line_items[0].quantity". If you can tell which digits are likely but are not sure, give your best reading AND
    list the field. If the digits are covered, torn off or illegible, use null and list the field. Use an empty list if everything was clear.
12. If the image is not a receipt or invoice, return empty line_items, null values and
    unreadable_fields = ["document"].
"""

WESTERN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def _strip_fences(text: str) -> str:
    return FENCE.sub("", text.strip()).strip()


def _short(exc: Exception, limit: int = 220) -> str:
    message = str(exc).strip().replace("\n", " ")
    return message[:limit] + ("…" if len(message) > limit else "")


# ---------------------------------------------------------------------------
# Gemini
# ---------------------------------------------------------------------------
@lru_cache(maxsize=2)
def _gemini_client(api_key: str, timeout_seconds: int):
    from google import genai
    from google.genai import types

    # The HTTP timeout (ms) frees the worker thread; asyncio.wait_for alone would leave it hanging.
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_seconds * 1000))


def _extract_gemini(content: bytes, mime_type: str, settings: Settings) -> AIInvoice:
    from google.genai import types

    client = _gemini_client(settings.gemini_api_key, settings.ai_timeout_seconds)
    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=[types.Part.from_bytes(data=content, mime_type=mime_type), EXTRACTION_PROMPT],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=AIInvoice,
            # Google advises leaving temperature at its default for Gemini 3 and later.
        ),
    )
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, AIInvoice):
        return parsed
    text = getattr(response, "text", None)
    if not text:
        raise MalformedResponseError("Gemini returned an empty response.")
    return AIInvoice.model_validate_json(_strip_fences(text))


# ---------------------------------------------------------------------------
# OpenAI
# ---------------------------------------------------------------------------
def _extract_openai(content: bytes, mime_type: str, settings: Settings) -> AIInvoice:
    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key, timeout=settings.ai_timeout_seconds, max_retries=1)

    if mime_type == "application/pdf":
        images = [(page, "image/png") for page in pdf_to_png_pages(content)]
    else:
        images = [(content, mime_type)]

    parts: list[dict] = [{"type": "text", "text": EXTRACTION_PROMPT}]
    for image_bytes, image_mime in images:
        b64 = base64.b64encode(image_bytes).decode("ascii")
        parts.append({"type": "image_url", "image_url": {"url": f"data:{image_mime};base64,{b64}", "detail": "high"}})

    # Newer SDKs expose .parse on chat.completions; older ones only under .beta
    parse = getattr(client.chat.completions, "parse", None) or client.beta.chat.completions.parse
    completion = parse(
        model=settings.openai_model,
        messages=[{"role": "user", "content": parts}],
        response_format=AIInvoice,
        temperature=0,
    )
    message = completion.choices[0].message
    if getattr(message, "refusal", None):
        raise ExtractionError(f"The AI model refused to process this file: {message.refusal}")
    if message.parsed is None:
        if message.content:
            return AIInvoice.model_validate_json(_strip_fences(message.content))
        raise MalformedResponseError("OpenAI returned an empty response.")
    return message.parsed


# ---------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------
NUMERIC_DATE = re.compile(r"(?<!\d)(\d{1,4})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4}|\d{2})(?!\d)")


def parse_printed_date(text: Optional[str]) -> Optional[str]:
    """Read a numeric date the Bangladeshi way (day first). Returns None when there is nothing to parse.

    Models read 23-12-26 as 2023-12-26 about as happily as 2026-12-23, so the rule lives here instead.
    """
    match = NUMERIC_DATE.search((text or "").translate(WESTERN_DIGITS))
    if not match:
        return None
    first, second, third = match.groups()
    if len(first) == 3:
        return None
    if len(first) == 4:
        year, month, day = int(first), int(second), int(third)
    else:
        day, month, year = int(first), int(second), int(third)
        if month > 12 >= day:  # 12/23/2026 can only be month first
            day, month = month, day
        if len(third) == 2:
            year += 2000
    try:
        return date_cls(year, month, day).isoformat()
    except ValueError:
        return None


HEADER_PATHS = {"document", *InvoiceData.model_fields} - {"line_items", "unreadable_fields"}
ITEM_PATH = re.compile(r"^line_items\[\d+\](\.(" + "|".join(LineItem.model_fields) + r"))?$")


def clean_paths(paths: list[str]) -> list[str]:
    """Keep only cells that exist in the app; the model sometimes invents paths or names our internal fields."""
    renamed = ("date" if p.strip() == "date_text" else p.strip() for p in paths)
    return list(dict.fromkeys(p for p in renamed if p in HEADER_PATHS or ITEM_PATH.match(p)))


def finalize(result: AIInvoice) -> InvoiceData:
    data = InvoiceData.model_validate(result.model_dump(exclude={"date_text"}))
    data.unreadable_fields = clean_paths(data.unreadable_fields)
    data.date = parse_printed_date(result.date_text) or data.date
    return data


# ---------------------------------------------------------------------------
# Error mapping
# ---------------------------------------------------------------------------
def _status_code(exc: Exception) -> Optional[int]:
    """HTTP status from google-genai (`code`) or openai (`status_code`) exceptions."""
    for attr in ("status_code", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    return None


def provider_error(exc: Exception, settings: Settings) -> ExtractionError:
    """Map a provider exception to a clear message, using the HTTP status rather than message text."""
    status = _status_code(exc)
    logger.warning("AI provider error (status=%s): %s", status, _short(exc))

    if isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower():
        return ExtractionError(
            f"The AI service did not respond within {settings.ai_timeout_seconds}s. Please try again.", "timeout"
        )
    # Gemini answers 400 (not 401) for a bad key
    if status in (401, 403) or (status == 400 and "api key" in str(exc).lower()):
        return ExtractionError("The AI provider rejected the API key. Check your .env file.", "auth")
    if status == 404:
        return ExtractionError(
            f"The AI model '{settings.model_name}' is not available for this API key. "
            "Set a current model name in backend/.env.",
            "model_not_found",
        )
    if status == 429:
        if "perday" in str(exc).lower():
            return ExtractionError("Today's free AI quota for this model is used up. Try again tomorrow.", "daily_quota")
        return ExtractionError(
            "AI rate limit / free quota reached. Wait a minute; if it keeps failing, today's quota is used up.",
            "rate_limit",
        )
    if status is not None and status >= 500:
        return ExtractionError("The AI service is overloaded right now. Please retry shortly.", "overloaded")
    return ExtractionError(f"AI provider error: {_short(exc)}", "provider")


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
async def extract_invoice(content: bytes, mime_type: str, gemini_model: str = "") -> InvoiceData:
    settings = get_settings()
    if gemini_model:
        settings = settings.model_copy(update={"gemini_model": gemini_model})
    if not settings.ai_configured:
        key_name = "OPENAI_API_KEY" if settings.provider == "openai" else "GEMINI_API_KEY"
        raise ExtractionError(f"No AI API key configured. Set {key_name} in backend/.env or turn on Demo Mode.", "auth")

    worker = _extract_openai if settings.provider == "openai" else _extract_gemini

    malformed = busy = 0
    while True:
        try:
            result = await asyncio.wait_for(
                asyncio.to_thread(worker, content, mime_type, settings),
                timeout=settings.ai_timeout_seconds + 5,  # the HTTP client's own timeout fires first
            )
            return finalize(result)
        except (MalformedResponseError, ValidationError, json.JSONDecodeError) as exc:
            malformed += 1
            if malformed > 1:
                raise ExtractionError(
                    "The AI returned malformed data twice. Try a clearer photo or try again.", "malformed"
                ) from exc
        except ExtractionError:
            raise
        except Exception as exc:  # provider / network errors
            error = provider_error(exc, settings)
            # Other 5xx errors (e.g. 504) can take a minute each, so they are retried only once
            allowed = len(BUSY_DELAYS) if _status_code(exc) == 503 else 1
            if error.code != "overloaded" or busy >= allowed:
                raise error from exc
            await asyncio.sleep(BUSY_DELAYS[busy])
            busy += 1
