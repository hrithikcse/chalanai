"""Application settings loaded from environment variables / .env file."""
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # AI provider: "gemini" or "openai"
    ai_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # "always": read every receipt twice and flag whatever the two reads disagree on (2 AI calls each).
    # "auto": second read only for poor photos or failed math. Cheaper, but a misread date or memo number
    # can then pass as Verified, because no arithmetic protects those fields.
    double_check: Literal["always", "auto"] = "always"
    # Bengali receipts are never Verified until a person confirms them. In our benchmark the free models misread
    # Bengali digits on about half of the receipts, sometimes the same way twice.
    confirm_bengali: bool = True
    # Optional different Gemini model for the second read. Two models rarely make the same mistake.
    gemini_check_model: str = ""

    # When true, every request uses the built-in mock engine (no API key needed)
    mock_mode: bool = False

    ai_timeout_seconds: int = 60
    max_file_size_mb: int = 10
    max_files_per_request: int = 20
    max_parallel_extractions: int = 3

    # When set, real AI extraction needs this code (Demo Mode stays open to everyone).
    # ALWAYS set it on a public deployment, otherwise strangers can spend your AI quota.
    access_code: str = ""
    # Hard cap on AI calls per UTC day across all visitors (0 = no cap)
    daily_ai_limit: int = 200
    # Uploads allowed per client IP per minute
    uploads_per_minute: int = 60

    # Comma-separated list of allowed frontend origins, or "*"
    allowed_origins: str = "http://localhost:3000"

    database_path: str = "data/chalanai.db"
    upload_dir: str = "data/uploads"

    # Money tolerance (in currency units) when comparing totals
    total_tolerance: float = 1.0

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def provider(self) -> str:
        return "openai" if self.ai_provider.strip().lower() == "openai" else "gemini"

    @property
    def model_name(self) -> str:
        return self.openai_model if self.provider == "openai" else self.gemini_model

    @property
    def ai_configured(self) -> bool:
        key = self.openai_api_key if self.provider == "openai" else self.gemini_api_key
        return bool(key.strip())

    @property
    def access_code_required(self) -> bool:
        return bool(self.access_code.strip())

    @property
    def max_file_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
