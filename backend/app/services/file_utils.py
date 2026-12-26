"""File type detection and image / PDF preprocessing."""
import io

from PIL import Image, ImageOps, UnidentifiedImageError

from .errors import ExtractionError
from .heavy import one_at_a_time

ALLOWED_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}

MAX_IMAGE_SIDE = 2400
MAX_AI_IMAGE_BYTES = 4 * 1024 * 1024
MAX_PDF_PAGES = 10
# Reject decompression bombs instead of only warning about them
Image.MAX_IMAGE_PIXELS = 50_000_000


def sniff_mime(content: bytes) -> str | None:
    """Detect the real file type from magic bytes (never trust the client's content-type)."""
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    if content[:1024].lstrip().startswith(b"%PDF"):
        return "application/pdf"
    return None


@one_at_a_time
def prepare_image(content: bytes) -> tuple[bytes, str]:
    """Fix EXIF rotation and downscale oversized images before sending them to the AI."""
    try:
        img = Image.open(io.BytesIO(content))
        if img.width * img.height > Image.MAX_IMAGE_PIXELS:
            raise ExtractionError("Image resolution is too large.")
        source_format = img.format  # exif_transpose returns a copy without .format
        full_size = max(img.size)
        if full_size > MAX_IMAGE_SIDE:
            img.draft("RGB", (MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))  # JPEG: decode at reduced size, far less memory
        img.load()
    except Image.DecompressionBombError as exc:
        raise ExtractionError("Image resolution is too large.") from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise ExtractionError("Image file is corrupted or could not be decoded.") from exc

    rotated = img.getexif().get(0x0112, 1) != 1
    needs_resize = full_size > MAX_IMAGE_SIDE
    if not rotated and not needs_resize and len(content) <= MAX_AI_IMAGE_BYTES and source_format in ("JPEG", "PNG"):
        return content, "image/jpeg" if source_format == "JPEG" else "image/png"

    img = ImageOps.exif_transpose(img)

    if needs_resize:
        img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE), Image.Resampling.LANCZOS)
    if img.mode not in ("RGB", "L"):
        background = Image.new("RGB", img.size, (255, 255, 255))
        rgba = img.convert("RGBA")
        background.paste(rgba, mask=rgba.split()[-1])
        img = background
    out = io.BytesIO()
    img.convert("RGB").save(out, format="JPEG", quality=88, optimize=True)
    return out.getvalue(), "image/jpeg"


@one_at_a_time
def pdf_to_png_pages(content: bytes, max_pages: int = MAX_PDF_PAGES) -> list[bytes]:
    """Render the first pages of a PDF to PNG (used for providers that do not accept PDFs)."""
    try:
        import pymupdf as fitz  # PyMuPDF >= 1.24
    except ImportError:  # pragma: no cover - older PyMuPDF
        import fitz  # type: ignore

    try:
        doc = fitz.open(stream=content, filetype="pdf")
    except Exception as exc:
        raise ExtractionError("PDF is corrupted or password-protected.") from exc

    pages: list[bytes] = []
    try:
        if doc.needs_pass:
            raise ExtractionError("PDF is password-protected.")
        if doc.page_count == 0:
            raise ExtractionError("PDF has no pages.")
        if doc.page_count > MAX_PDF_PAGES:
            raise ExtractionError(f"PDF has {doc.page_count} pages; the maximum is {MAX_PDF_PAGES}. Split it first.")
        for index in range(min(doc.page_count, max_pages)):
            page = doc.load_page(index)
            # 2x for sharp text, but never more than MAX_IMAGE_SIDE pixels on a huge page
            scale = min(2.0, MAX_IMAGE_SIDE / max(page.rect.width, page.rect.height, 1))
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale))
            pages.append(pix.tobytes("png"))
    finally:
        doc.close()
    return pages


def validate_pdf(content: bytes) -> None:
    """Make sure a PDF opens before it is sent anywhere."""
    pdf_to_png_pages(content, max_pages=1)
