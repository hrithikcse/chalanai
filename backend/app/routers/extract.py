"""POST /api/extract — upload one or many receipts, extract + validate + store them."""
import asyncio
import hashlib
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, Request, UploadFile

from .. import database
from ..config import get_settings
from ..schemas import ExtractResult
from ..security import Owner, access_code_ok, client_ip, upload_limiter
from ..services.errors import ExtractionError
from ..services.file_utils import ALLOWED_TYPES, prepare_image, sniff_mime, validate_pdf
from ..services.mock_engine import mock_extract
from ..services.pipeline import extract_checked
from ..services.validator import validate_invoice

router = APIRouter(tags=["extraction"])
logger = logging.getLogger("chalanai")


async def _process_one(upload: UploadFile, use_mock: bool, semaphore: asyncio.Semaphore, owner: str) -> ExtractResult:
    settings = get_settings()
    filename = (upload.filename or "receipt").strip() or "receipt"
    try:
        content = await upload.read(settings.max_file_bytes + 1)
        if not content:
            raise ExtractionError("File is empty.")
        if len(content) > settings.max_file_bytes:
            raise ExtractionError(f"File is larger than {settings.max_file_size_mb} MB.")

        mime_type = sniff_mime(content)
        if mime_type not in ALLOWED_TYPES:
            raise ExtractionError("Unsupported file type. Please upload JPG, PNG, WEBP or PDF.")

        if mime_type == "application/pdf":
            await asyncio.to_thread(validate_pdf, content)
            ai_bytes, ai_mime = content, mime_type
        else:
            ai_bytes, ai_mime = await asyncio.to_thread(prepare_image, content)

        async with semaphore:
            if use_mock:
                data = await mock_extract(content)
            else:
                today = datetime.now(timezone.utc).date().isoformat()

                async def reserve() -> bool:
                    return await asyncio.to_thread(database.reserve_ai_call, today, settings.daily_ai_limit)

                if not await reserve():
                    raise ExtractionError(
                        "Today's AI limit for this server is used up. Try Demo Mode or come back tomorrow.", "daily_limit"
                    )
                data = await extract_checked(ai_bytes, ai_mime, reserve)

        validation = validate_invoice(data, settings.total_tolerance)

        invoice_id = uuid.uuid4().hex
        upload_dir = Path(settings.upload_dir)
        upload_dir.mkdir(parents=True, exist_ok=True)
        file_path = upload_dir / f"{invoice_id}{ALLOWED_TYPES[mime_type]}"
        await asyncio.to_thread(file_path.write_bytes, content)

        record = await asyncio.to_thread(
            lambda: database.insert_invoice(
                invoice_id=invoice_id,
                filename=filename,
                mime_type=mime_type,
                created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                source="demo" if use_mock else "ai",
                data=data,
                validation=validation,
                file_path=str(file_path),
                owner=owner,
                file_hash=hashlib.sha256(content).hexdigest(),
            )
        )
        return ExtractResult(filename=filename, ok=True, invoice=record)
    except ExtractionError as exc:
        return ExtractResult(filename=filename, ok=False, error=str(exc), error_code=exc.code)
    except Exception:  # never let one bad file break the whole batch
        logger.exception("Unexpected failure while processing an upload")
        return ExtractResult(filename=filename, ok=False, error="Unexpected server error. Please try again.", error_code="internal")
    finally:
        await upload.close()


@router.post("/extract", response_model=list[ExtractResult])
async def extract(
    request: Request,
    owner: Owner,
    files: list[UploadFile] = File(..., description="Receipt images (JPG/PNG/WEBP) or PDFs"),
    demo: bool = Form(False, description="Use the built-in mock engine instead of the AI API"),
    x_access_code: Annotated[Optional[str], Header()] = None,
) -> list[ExtractResult]:
    settings = get_settings()
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded.")
    if len(files) > settings.max_files_per_request:
        raise HTTPException(
            status_code=400, detail=f"Too many files. Maximum is {settings.max_files_per_request} per upload."
        )

    if not upload_limiter.allow(client_ip(request), settings.uploads_per_minute, cost=len(files)):
        raise HTTPException(status_code=429, detail="Too many uploads. Wait a minute and try again.")

    use_mock = demo or settings.mock_mode
    if not use_mock and not access_code_ok(x_access_code):
        raise HTTPException(status_code=403, detail="Real AI extraction needs a valid access code. Demo Mode is open to everyone.")
    semaphore = asyncio.Semaphore(max(1, settings.max_parallel_extractions))
    return list(await asyncio.gather(*(_process_one(f, use_mock, semaphore, owner) for f in files)))
