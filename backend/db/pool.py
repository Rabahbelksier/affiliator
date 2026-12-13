"""Async PostgreSQL connection pool for Supabase with graceful degradation."""

from __future__ import annotations

import logging
import ssl
from typing import Optional

import asyncpg

from backend.config import Settings

logger = logging.getLogger("backend.db.pool")


class DatabasePool:
    """Manages the asyncpg connection pool against Supabase PostgreSQL."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._pool: Optional[asyncpg.Pool] = None

    @property
    def is_connected(self) -> bool:
        return self._pool is not None

    @property
    def pool(self) -> asyncpg.Pool:
        if self._pool is None:
            raise RuntimeError("Database pool is not connected")
        return self._pool

    async def connect(self) -> bool:
        dsn = self._settings.supabase_database_url
        if not dsn:
            logger.error("SUPABASE_DATABASE_URL is not configured")
            return False

        ssl_ctx: Optional[ssl.SSLContext] = None
        if "localhost" not in dsn and "127.0.0.1" not in dsn:
            ssl_ctx = ssl.create_default_context()
            ssl_ctx.check_hostname = False
            ssl_ctx.verify_mode = ssl.CERT_NONE

        try:
            self._pool = await asyncpg.create_pool(
                dsn=dsn,
                min_size=self._settings.db_pool_min_size,
                max_size=self._settings.db_pool_max_size,
                command_timeout=self._settings.db_command_timeout,
                ssl=ssl_ctx,
                statement_cache_size=0,  # Required for Supabase PgBouncer transaction pooling
            )
            async with self._pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            logger.info("Connected to Supabase PostgreSQL successfully")
            return True
        except Exception as exc:
            logger.error("Failed to connect to Supabase PostgreSQL: %s", exc)
            self._pool = None
            return False

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None
            logger.info("Closed Supabase PostgreSQL connection pool")
