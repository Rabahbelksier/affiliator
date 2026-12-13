"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ALGIERS_TZ = ZoneInfo("Africa/Algiers")
DEFAULT_MODIRATEUR_ID = "00000"
SUPPORTED_COUNTRIES = ("DZ", "FR", "ES", "BR", "SA", "US")
SUPPORTED_LANGUAGES = ("ar", "en")
ALIEXPRESS_API_URL = "https://api-sg.aliexpress.com/sync"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database (Supabase PostgreSQL)
    supabase_database_url: str = Field(
        default_factory=lambda: (
            os.getenv("SUPABASE_DATABASE_URL")
            or os.getenv("DATABASE_URL")
            or ""
        )
    )
    db_pool_min_size: int = 2
    db_pool_max_size: int = 20
    db_command_timeout: float = 15.0

    # External Scraping Fallback API (title & image only)
    bot_scrape_url: str = Field(
        default_factory=lambda: os.getenv("BOT_SCRAPE_URL", "").strip()
    )
    scrape_api_key: str = Field(
        default_factory=lambda: os.getenv("SCRAPE_API_KEY", "").strip()
    )

    # Security & Encryption
    encryption_key: str = Field(
        default_factory=lambda: os.getenv("ENCRYPTION_KEY", "").strip()
    )
    api_auth_token: str = Field(
        default_factory=lambda: os.getenv("API_AUTH_TOKEN", "").strip()
    )

    # Cache
    product_cache_ttl_seconds: int = 86400  # 24 hours
    marketer_cache_ttl_seconds: int = 30
    cache_max_size: int = 10000

    # Telegram Multi-Bot Manager
    enable_telegram_bots: bool = True
    bot_poll_interval_seconds: int = 30

    # Scheduler (daily & monthly counter rollover)
    enable_scheduler: bool = True

    # HTTP Server
    host: str = "0.0.0.0"
    port: int = Field(default_factory=lambda: int(os.getenv("BACKEND_PORT", os.getenv("PORT", "8000"))))
    log_level: str = "INFO"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
