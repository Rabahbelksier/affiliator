"""Multi-tenant Telegram Bot Manager (Section 11).

Responsibilities:
- Poll "modirateur" every ~30 seconds to detect new marketers and token changes.
- Start newly configured bots automatically without restarting the backend.
- Stop old bot instance and start new one when a marketer's token changes.
- Log invalid/missing tokens and isolate failures so all other bots keep running.
- Never restart unaffected bots.
- Keep running a marketer's bot token even if subscription_bot has expired
  (subscription fallback is applied at runtime inside handlers/services).
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Dict, Optional

from telegram.ext import Application

from backend.db.repositories import PlatformRepository
from backend.services.cache import PlatformCache
from backend.services.offer_service import OfferService
from backend.services.product_service import ProductService
from backend.services.security import CredentialCipher, redact_secret
from backend.services.subscription import SubscriptionResolver
from backend.telegram_bots.handlers import MarketerBotHandlers, configure_bot_menu

logger = logging.getLogger("backend.telegram_bots.manager")


@dataclass
class RunningBotInstance:
    modirateur_id: str
    token: str
    application: Application


class MultiBotManager:
    """Manages the lifecycle of all marketer Telegram bots concurrently."""

    def __init__(
        self,
        *,
        repo: PlatformRepository,
        cipher: CredentialCipher,
        resolver: SubscriptionResolver,
        product_service: ProductService,
        offer_service: OfferService,
        cache: PlatformCache,
        poll_interval_seconds: int = 30,
    ) -> None:
        self._repo = repo
        self._cipher = cipher
        self._resolver = resolver
        self._product_service = product_service
        self._offer_service = offer_service
        self._cache = cache
        self._poll_interval = poll_interval_seconds

        self._running: Dict[str, RunningBotInstance] = {}
        self._failed_tokens: Dict[str, str] = {}
        self._poll_task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

    @property
    def running_bot_ids(self) -> list[str]:
        return sorted(self._running.keys())

    async def start(self) -> None:
        self._stop_event.clear()
        await self.sync_bots_once()
        self._poll_task = asyncio.create_task(self._poll_loop())
        logger.info(
            "MultiBotManager started (poll_interval=%ds, active_bots=%d)",
            self._poll_interval,
            len(self._running),
        )

    async def stop(self) -> None:
        self._stop_event.set()
        if self._poll_task:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
            self._poll_task = None

        for mid in list(self._running.keys()):
            await self._stop_bot(mid)
        logger.info("MultiBotManager stopped all bots cleanly")

    async def _poll_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self._poll_interval)
                break
            except asyncio.TimeoutError:
                await self.sync_bots_once()

    async def sync_bots_once(self) -> Dict[str, int]:
        """Inspect all marketers and reconcile running bots without disturbing unaffected ones."""
        summary = {"started": 0, "restarted": 0, "stopped": 0, "failed": 0, "unchanged": 0}
        try:
            marketers = await self._repo.list_marketers()
        except Exception as exc:
            logger.error("MultiBotManager failed to query marketers: %s", exc)
            return summary

        seen_ids = set()

        for row in marketers:
            mid = str(row["modirateur_id"])
            seen_ids.add(mid)

            # Immediately invalidate affiliate cache if tracking ID / API creds changed
            self._cache.detect_and_invalidate_marketer_changes(row)

            token = (self._cipher.decrypt(row.get("telegram_teken")) or "").strip()
            existing = self._running.get(mid)

            if not token:
                if existing is not None:
                    logger.info("Bot token removed for modirateur_id=%s; stopping bot", mid)
                    await self._stop_bot(mid)
                    summary["stopped"] += 1
                continue

            if existing is not None and existing.token == token:
                summary["unchanged"] += 1
                continue

            # Avoid hammering Telegram API repeatedly for the exact same known-bad token
            if self._failed_tokens.get(mid) == token:
                continue

            if existing is not None and existing.token != token:
                logger.info(
                    "Detected Telegram token change for modirateur_id=%s (%s -> %s); restarting bot",
                    mid,
                    redact_secret(existing.token),
                    redact_secret(token),
                )
                await self._stop_bot(mid)
                ok = await self._start_bot(mid, token)
                if ok:
                    summary["restarted"] += 1
                else:
                    summary["failed"] += 1
                continue

            # Brand new marketer or newly configured token
            ok = await self._start_bot(mid, token)
            if ok:
                summary["started"] += 1
            else:
                summary["failed"] += 1

        # Stop bots for marketers deleted from DB
        for mid in list(self._running.keys()):
            if mid not in seen_ids:
                logger.info("Marketer %s removed from database; stopping bot", mid)
                await self._stop_bot(mid)
                summary["stopped"] += 1

        return summary

    async def _build_application(self, modirateur_id: str, token: str) -> Application:
        app = Application.builder().token(token).build()
        handlers = MarketerBotHandlers(
            modirateur_id=modirateur_id,
            repo=self._repo,
            resolver=self._resolver,
            product_service=self._product_service,
            offer_service=self._offer_service,
        )
        handlers.register(app)
        return app

    async def _start_bot(self, modirateur_id: str, token: str) -> bool:
        app: Optional[Application] = None
        try:
            app = await self._build_application(modirateur_id, token)
            await app.initialize()
            await configure_bot_menu(app.bot)
            await app.start()
            if app.updater is not None:
                await app.updater.start_polling(drop_pending_updates=True)
            self._running[modirateur_id] = RunningBotInstance(
                modirateur_id=modirateur_id,
                token=token,
                application=app,
            )
            self._failed_tokens.pop(modirateur_id, None)
            logger.info(
                "Started Telegram bot for modirateur_id=%s (token=%s)",
                modirateur_id,
                redact_secret(token),
            )
            return True
        except Exception as exc:
            self._failed_tokens[modirateur_id] = token
            logger.error(
                "Invalid or failed Telegram bot token for modirateur_id=%s (token=%s): %s",
                modirateur_id,
                redact_secret(token),
                exc,
            )
            if app is not None:
                try:
                    await app.shutdown()
                except Exception:
                    pass
            return False

    async def _stop_bot(self, modirateur_id: str) -> None:
        instance = self._running.pop(modirateur_id, None)
        if instance is None:
            return
        try:
            if instance.application.updater is not None and instance.application.updater.running:
                await instance.application.updater.stop()
            await instance.application.stop()
            await instance.application.shutdown()
            logger.info("Stopped Telegram bot for modirateur_id=%s", modirateur_id)
        except Exception as exc:
            logger.warning("Error while stopping bot for modirateur_id=%s: %s", modirateur_id, exc)
