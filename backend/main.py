"""Centralized Multi-Tenant AliExpress Affiliate Platform — FastAPI Application Entrypoint."""

from __future__ import annotations

import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.config import Settings, get_settings
from backend.db.pool import DatabasePool
from backend.db.repositories import PlatformRepository
from backend.db.schema_manager import initialize_and_verify_schema
from backend.routers import app_api, health, landing_api
from backend.services.aliexpress_api import AliExpressApiClient
from backend.services.cache import PlatformCache
from backend.services.offer_service import OfferService
from backend.services.product_service import ProductService
from backend.services.scheduler import CounterRolloverScheduler
from backend.services.scraper import ExternalScraperService
from backend.services.security import CredentialCipher
from backend.services.subscription import SubscriptionResolver
from backend.telegram_bots.manager import MultiBotManager


class MobileWebFiles(StaticFiles):
    """Serve the Expo web export and use its entry page for client-side routes."""

    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            accepts_html = any(
                name.lower() == b"accept" and b"text/html" in value.lower()
                for name, value in scope.get("headers", [])
            )
            if (
                exc.status_code == 404
                and accepts_html
                and not path.lstrip("/").startswith("api/")
            ):
                return await super().get_response("index.html", scope)
            raise


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        stream=sys.stdout,
    )
    # Prevent third-party HTTP loggers from leaking secret query params (e.g. bot tokens / scrape keys)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("telegram").setLevel(logging.WARNING)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)
    logger = logging.getLogger("backend.main")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db_pool = DatabasePool(cfg)
        cache = PlatformCache(
            ttl_seconds=cfg.product_cache_ttl_seconds,
            max_size=cfg.cache_max_size,
        )
        cipher = CredentialCipher(cfg.encryption_key)
        api_client = AliExpressApiClient()
        scraper = ExternalScraperService(cfg, cache)

        app.state.settings = cfg
        app.state.db_pool = db_pool
        app.state.cache = cache
        app.state.cipher = cipher
        app.state.api_client = api_client
        app.state.scraper = scraper
        app.state.schema_report = None
        app.state.bot_manager = None
        app.state.scheduler = None

        connected = await db_pool.connect()
        if connected:
            try:
                report = await initialize_and_verify_schema(db_pool.pool)
                app.state.schema_report = report
            except Exception as exc:
                logger.error("Schema initialization/verification error: %s", exc)

            repo = PlatformRepository(db_pool.pool)
            resolver = SubscriptionResolver(repo, cipher, cache)
            product_service = ProductService(repo, resolver, api_client, scraper, cache)
            offer_service = OfferService(repo, resolver, product_service, cache)

            app.state.repo = repo
            app.state.subscription_resolver = resolver
            app.state.product_service = product_service
            app.state.offer_service = offer_service

            if cfg.enable_scheduler:
                scheduler = CounterRolloverScheduler(repo)
                scheduler.start()
                app.state.scheduler = scheduler

            if cfg.enable_telegram_bots:
                bot_manager = MultiBotManager(
                    repo=repo,
                    cipher=cipher,
                    resolver=resolver,
                    product_service=product_service,
                    offer_service=offer_service,
                    cache=cache,
                    poll_interval_seconds=cfg.bot_poll_interval_seconds,
                )
                await bot_manager.start()
                app.state.bot_manager = bot_manager
        else:
            logger.warning(
                "Backend started in degraded mode: Supabase PostgreSQL is currently unreachable"
            )

        try:
            yield
        finally:
            if app.state.bot_manager is not None:
                await app.state.bot_manager.stop()
            if app.state.scheduler is not None:
                app.state.scheduler.shutdown()
            await api_client.close()
            await db_pool.close()

    app = FastAPI(
        title="Multi-Tenant AliExpress Affiliate Platform API",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(app_api.router)
    app.include_router(landing_api.router)

    mobile_web_dir = os.getenv("MOBILE_WEB_DIR", "").strip()
    if mobile_web_dir and (Path(mobile_web_dir) / "index.html").is_file():
        app.mount(
            "/",
            MobileWebFiles(directory=mobile_web_dir, html=True),
            name="mobile-web",
        )

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run("backend.main:app", host=cfg.host, port=cfg.port, reload=False)
