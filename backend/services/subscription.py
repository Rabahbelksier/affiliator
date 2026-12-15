"""Independent subscription evaluation and marketer fallback resolution.

Implements Section 5 & Section 6 of the Master Project Specification verbatim:
- Evaluated in Africa/Algiers timezone.
- App subscription ("subscription_app") and Bot subscription ("subscription_bot") are completely independent.
- Fallback is triggered ONLY by subscription expiration, NEVER by empty fields.
- Original modirateur_id is ALWAYS preserved in user records; fallback is runtime-only.
- Landing page rule (Section 6.3): uses original marketer if AT LEAST ONE subscription is active;
  falls back to "00000" ONLY when BOTH subscription_app AND subscription_bot are expired.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any, Dict, Literal, Optional

from backend.config import ALGIERS_TZ, DEFAULT_MODIRATEUR_ID
from backend.db.repositories import PlatformRepository
from backend.services.cache import PlatformCache
from backend.services.security import CredentialCipher

logger = logging.getLogger("backend.services.subscription")

InterfaceType = Literal["app", "bot", "landing"]


def parse_subscription_expiry(value: Any) -> Optional[datetime]:
    """Parse a subscription value into a timezone-aware datetime in Africa/Algiers.

    Supports datetime, date, ISO strings, YYYY-MM-DD strings, and boolean/status strings.
    Returns None if missing/unparseable (treated as expired unless explicitly active).
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=ALGIERS_TZ)
        return value.astimezone(ALGIERS_TZ)
    if isinstance(value, date):
        # End of day in Africa/Algiers so a date-only expiry covers the whole day
        return datetime.combine(value, time(23, 59, 59), tzinfo=ALGIERS_TZ)
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        lower = raw.lower()
        if lower in ("expired", "false", "0", "inactive", "none", "null"):
            return datetime(1970, 1, 1, tzinfo=ALGIERS_TZ)
        if lower in ("active", "true", "1", "unlimited", "lifetime"):
            return datetime(2099, 12, 31, 23, 59, 59, tzinfo=ALGIERS_TZ)
        # Try ISO datetime
        try:
            iso_val = raw.replace("Z", "+00:00")
            parsed_dt = datetime.fromisoformat(iso_val)
            if parsed_dt.tzinfo is None:
                if len(raw) == 10:  # YYYY-MM-DD
                    return datetime.combine(parsed_dt.date(), time(23, 59, 59), tzinfo=ALGIERS_TZ)
                return parsed_dt.replace(tzinfo=ALGIERS_TZ)
            return parsed_dt.astimezone(ALGIERS_TZ)
        except ValueError:
            pass
        # Try common slash/space formats
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                parsed = datetime.strptime(raw, fmt)
                if "%H" not in fmt:
                    parsed = datetime.combine(parsed.date(), time(23, 59, 59))
                return parsed.replace(tzinfo=ALGIERS_TZ)
            except ValueError:
                continue
    return None


def is_subscription_active(value: Any, now: Optional[datetime] = None) -> bool:
    """Return True if the subscription value represents an active subscription in Africa/Algiers."""
    if isinstance(value, bool):
        return value
    expiry = parse_subscription_expiry(value)
    if expiry is None:
        return False
    current = now.astimezone(ALGIERS_TZ) if now else datetime.now(ALGIERS_TZ)
    return expiry >= current


@dataclass
class EffectiveMarketerContext:
    original_modirateur_id: str
    effective_modirateur_id: str
    interface: InterfaceType
    is_fallback: bool
    app_subscription_active: bool
    bot_subscription_active: bool
    marketer: Dict[str, Any]
    app_key: str
    app_secret: str
    tracking_id: str


class SubscriptionResolver:
    """Resolves the effective marketer configuration on every request without server restarts."""

    def __init__(
        self,
        repo: PlatformRepository,
        cipher: CredentialCipher,
        cache: Optional[PlatformCache] = None,
    ) -> None:
        self._repo = repo
        self._cipher = cipher
        self._cache = cache

    async def resolve(
        self,
        original_modirateur_id: str,
        interface: InterfaceType,
        now: Optional[datetime] = None,
    ) -> EffectiveMarketerContext:
        orig_id = (original_modirateur_id or DEFAULT_MODIRATEUR_ID).strip()
        original_row = await self._repo.get_marketer(orig_id)
        if original_row is None:
            original_row = await self._repo.get_marketer_by_utilisateur(orig_id)
            if original_row is not None:
                orig_id = str(original_row["modirateur_id"])

        if original_row is None:
            logger.warning(
                "Marketer '%s' not found; falling back to default '%s' for interface=%s",
                orig_id,
                DEFAULT_MODIRATEUR_ID,
                interface,
            )
            default_row = await self._repo.get_marketer(DEFAULT_MODIRATEUR_ID)
            if default_row is None:
                raise LookupError(
                    f"Neither marketer '{orig_id}' nor default marketer '{DEFAULT_MODIRATEUR_ID}' exists"
                )
            return self._build_context(
                original_modirateur_id=orig_id,
                effective_row=default_row,
                interface=interface,
                is_fallback=True,
                app_active=False,
                bot_active=False,
            )

        if self._cache:
            self._cache.detect_and_invalidate_marketer_changes(original_row)

        app_active = is_subscription_active(original_row.get("subscription_app"), now=now)
        bot_active = is_subscription_active(original_row.get("subscription_bot"), now=now)

        # Default marketer "00000" is always its own effective config
        if orig_id == DEFAULT_MODIRATEUR_ID:
            return self._build_context(
                original_modirateur_id=orig_id,
                effective_row=original_row,
                interface=interface,
                is_fallback=False,
                app_active=app_active,
                bot_active=bot_active,
            )

        # Determine fallback strictly per Section 6 rules
        use_fallback = False
        if interface == "app":
            use_fallback = not app_active
        elif interface == "bot":
            use_fallback = not bot_active
        elif interface == "landing":
            # Section 6.3: fallback ONLY when BOTH subscriptions have expired
            use_fallback = (not app_active) and (not bot_active)

        if use_fallback:
            default_row = await self._repo.get_marketer(DEFAULT_MODIRATEUR_ID)
            if default_row is None:
                raise LookupError(
                    f"Default fallback marketer '{DEFAULT_MODIRATEUR_ID}' is missing in database"
                )
            if self._cache:
                self._cache.detect_and_invalidate_marketer_changes(default_row)
            logger.info(
                "Subscription fallback active: original=%s -> effective=%s (interface=%s, app_active=%s, bot_active=%s)",
                orig_id,
                DEFAULT_MODIRATEUR_ID,
                interface,
                app_active,
                bot_active,
            )
            return self._build_context(
                original_modirateur_id=orig_id,
                effective_row=default_row,
                interface=interface,
                is_fallback=True,
                app_active=app_active,
                bot_active=bot_active,
            )

        return self._build_context(
            original_modirateur_id=orig_id,
            effective_row=original_row,
            interface=interface,
            is_fallback=False,
            app_active=app_active,
            bot_active=bot_active,
        )

    def _build_context(
        self,
        *,
        original_modirateur_id: str,
        effective_row: Dict[str, Any],
        interface: InterfaceType,
        is_fallback: bool,
        app_active: bool,
        bot_active: bool,
    ) -> EffectiveMarketerContext:
        app_key = (self._cipher.decrypt(effective_row.get("app_key")) or "").strip()
        app_secret = (self._cipher.decrypt(effective_row.get("app_secret")) or "").strip()

        if interface == "bot":
            tracking_id = (effective_row.get("bot_traking_id") or "").strip()
        else:
            tracking_id = (effective_row.get("app_traking_id") or "").strip()

        return EffectiveMarketerContext(
            original_modirateur_id=original_modirateur_id,
            effective_modirateur_id=str(effective_row["modirateur_id"]),
            interface=interface,
            is_fallback=is_fallback,
            app_subscription_active=app_active,
            bot_subscription_active=bot_active,
            marketer=effective_row,
            app_key=app_key,
            app_secret=app_secret,
            tracking_id=tracking_id,
        )
