"""ChalanAI FastAPI application entry point.

Run locally:  uvicorn app.main:app --reload --port 8000
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .database import init_db
from .routers import export, extract, invoices
from .schemas import HealthResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("chalanai")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    s = get_settings()
    logger.info(
        "ChalanAI started — provider=%s model=%s ai_configured=%s mock_mode=%s",
        s.provider, s.model_name, s.ai_configured, s.mock_mode,
    )
    if s.ai_configured and not s.access_code_required:
        logger.warning("ACCESS_CODE is not set: anyone who can reach this server can use your AI quota.")
    yield


settings = get_settings()
app = FastAPI(
    title="ChalanAI API",
    description="Bengali & English receipt / invoice extraction and validation.",
    version="1.2.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def catch_unhandled(request: Request, call_next):
    """Turn crashes into JSON *inside* the CORS layer, so the browser can read the 500 response."""
    try:
        return await call_next(request)
    except Exception as exc:
        logger.exception("Unhandled error: %s", exc)
        return JSONResponse(status_code=500, content={"detail": "Internal server error. Check backend logs."})


allow_all = "*" in settings.origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if allow_all else settings.origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


app.include_router(extract.router, prefix="/api")
app.include_router(invoices.router, prefix="/api")
app.include_router(export.router, prefix="/api")


@app.get("/api/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    s = get_settings()
    return HealthResponse(
        status="ok",
        provider=s.provider,
        model=s.model_name,
        ai_configured=s.ai_configured,
        mock_mode=s.mock_mode,
        access_code_required=s.access_code_required,
        max_file_size_mb=s.max_file_size_mb,
        max_files_per_request=s.max_files_per_request,
    )


@app.get("/", tags=["system"])
def root() -> dict:
    return {"name": "ChalanAI API", "docs": "/docs", "health": "/api/health"}
