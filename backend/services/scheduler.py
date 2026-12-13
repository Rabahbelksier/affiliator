"""In-process scheduler for daily and monthly request counter rollovers in Africa/Algiers.

Per Section 21 of the Master Project Specification:
- Daily rollover at 00:00 Africa/Algiers:
    request_lastday = request_today; request_today = 0
- Monthly rollover on day 1 at 00:00 Africa/Algiers:
    requests_lastmonth = request_thismonth; request_thismonth = 0
- Idempotent within the running process (tracks last executed date/month keys in memory).
- NO additional database table or column is created for rollover tracking.
- Documented limitation: if the backend process is down at the exact 00:00 Africa/Algiers
  boundary, a missed rollover cannot be reconstructed without persistent state.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Dict, Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from backend.config import ALGIERS_TZ
from backend.db.repositories import PlatformRepository

logger = logging.getLogger("backend.services.scheduler")


class CounterRolloverScheduler:
    """Manages idempotent daily and monthly request counter rollovers."""

    def __init__(self, repo: PlatformRepository) -> None:
        self._repo = repo
        self._scheduler = AsyncIOScheduler(timezone=ALGIERS_TZ)
        self._last_daily_key: Optional[str] = None
        self._last_monthly_key: Optional[str] = None

    async def run_daily_rollover(self, now: Optional[datetime] = None) -> Optional[Dict[str, int]]:
        current = now.astimezone(ALGIERS_TZ) if now else datetime.now(ALGIERS_TZ)
        day_key = current.strftime("%Y-%m-%d")
        if self._last_daily_key == day_key:
            logger.info("Daily rollover already executed for %s; skipping duplicate run", day_key)
            return None

        result = await self._repo.rollover_daily_counters()
        self._last_daily_key = day_key
        logger.info("Completed daily rollover for %s: %s", day_key, result)
        return result

    async def run_monthly_rollover(self, now: Optional[datetime] = None) -> Optional[Dict[str, int]]:
        current = now.astimezone(ALGIERS_TZ) if now else datetime.now(ALGIERS_TZ)
        month_key = current.strftime("%Y-%m")
        if self._last_monthly_key == month_key:
            logger.info("Monthly rollover already executed for %s; skipping duplicate run", month_key)
            return None

        result = await self._repo.rollover_monthly_counters()
        self._last_monthly_key = month_key
        logger.info("Completed monthly rollover for %s: %s", month_key, result)
        return result

    def start(self) -> None:
        self._scheduler.add_job(
            self.run_daily_rollover,
            trigger=CronTrigger(hour=0, minute=0, timezone=ALGIERS_TZ),
            id="daily_request_rollover",
            replace_existing=True,
            misfire_grace_time=300,
        )
        self._scheduler.add_job(
            self.run_monthly_rollover,
            trigger=CronTrigger(day=1, hour=0, minute=0, timezone=ALGIERS_TZ),
            id="monthly_request_rollover",
            replace_existing=True,
            misfire_grace_time=300,
        )
        self._scheduler.start()
        logger.info("Started CounterRolloverScheduler (timezone=Africa/Algiers)")

    def shutdown(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)
            logger.info("Stopped CounterRolloverScheduler")
