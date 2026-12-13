"""Application configuration powered by pydantic-settings."""

from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_EVEN
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables and `.env`."""

    DATABASE_URL: str = "sqlite:///./swarnasetu.db"
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL_ID: str = "gemini-2.5-flash"
    VISION_TIMEOUT_S: float = Field(default=10.0, gt=0)
    VISION_MAX_IMAGE_MB: int = Field(default=8, ge=1)
    UPLOADS_DIR: str = "uploads"
    MEDIA_DIR: str = "media"
    CORS_ORIGINS: str = "http://localhost:3000"
    ENV: str = "development"
    SETTLEMENT_TOLERANCE_G: Decimal = Decimal("0.005")
    APP_VERSION: str = "0.1.0"
    AUTO_SEED: bool = Field(default=True)
    AUTH_SECRET: str | None = None
    AUTH_TOKEN_TTL_S: int = Field(default=86400, ge=60)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def _default_auto_seed_from_env(self) -> Settings:
        """Default AUTO_SEED to False in production unless explicitly overridden."""
        if "AUTO_SEED" not in self.model_fields_set:
            self.AUTO_SEED = self.ENV.strip().lower() != "production"
        return self

    @field_validator("SETTLEMENT_TOLERANCE_G", mode="before")
    @classmethod
    def _validate_tolerance(cls, value: Any) -> Decimal:
        """Ensure settlement tolerance is a non-negative 3-dp Decimal without float drift."""
        if isinstance(value, float):
            raise ValueError("SETTLEMENT_TOLERANCE_G must be a Decimal or string, not float.")
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
        if not dec.is_finite() or dec < Decimal("0"):
            raise ValueError("SETTLEMENT_TOLERANCE_G must be finite and non-negative.")
        return dec.quantize(Decimal("0.001"), rounding=ROUND_HALF_EVEN)

    @property
    def media_dir(self) -> Path:
        """Return the root directory used for generated static media (e.g. voice MP3s)."""
        return Path(self.MEDIA_DIR)

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse CORS_ORIGINS into a list of origin strings."""
        raw = self.CORS_ORIGINS.strip()
        if not raw:
            return []
        if raw.startswith("["):
            parsed = json.loads(raw)
            return [str(origin).strip() for origin in parsed if str(origin).strip()]
        return [origin.strip() for origin in raw.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached application settings instance."""
    return Settings()


settings = get_settings()
