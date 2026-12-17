"""Async PostgreSQL repositories for all shared Ali Affiliate & platform tables."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import asyncpg

from backend.config import DEFAULT_MODIRATEUR_ID

logger = logging.getLogger("backend.db.repositories")


def _row_to_dict(row: Optional[asyncpg.Record]) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    return dict(row)


def matches_country_list(country_field: Optional[str], target_country: str) -> bool:
    """Return True if target_country matches any comma-separated ISO code in country_field."""
    if not country_field or not target_country:
        return False
    target = target_country.strip().upper()
    codes = [c.strip().upper() for c in country_field.split(",") if c.strip()]
    return target in codes or "ALL" in codes


class PlatformRepository:
    """Data-access layer operating strictly on the agreed Supabase schema."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    # ── Marketers (modirateur) ────────────────────────────────────────────────

    async def get_marketer(self, modirateur_id: str) -> Optional[Dict[str, Any]]:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                'SELECT * FROM "modirateur" WHERE "modirateur_id" = $1 LIMIT 1',
                modirateur_id,
            )
            return _row_to_dict(row)

    async def get_marketer_by_utilisateur(self, utilisateur: str) -> Optional[Dict[str, Any]]:
        alias = (utilisateur or "").strip()
        if not alias:
            return None
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                '''
                SELECT *
                FROM "modirateur"
                WHERE LOWER(BTRIM(COALESCE("utilisateur", ''))) = LOWER($1)
                  AND BTRIM(COALESCE("utilisateur", '')) <> ''
                LIMIT 1
                ''',
                alias,
            )
            return _row_to_dict(row)

    async def list_marketers(self) -> List[Dict[str, Any]]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch('SELECT * FROM "modirateur" ORDER BY "modirateur_id"')
            return [dict(r) for r in rows]

    async def get_design_bot(
        self,
        modirateur_id: str,
        language: str,
    ) -> Optional[Dict[str, Any]]:
        language_code = (language or "ar").strip().lower()
        if language_code not in {"ar", "en"}:
            language_code = "ar"
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                '''
                SELECT *
                FROM "design_bot"
                WHERE "modirateur_id" = $1 AND "language" = $2
                LIMIT 1
                ''',
                modirateur_id,
                language_code,
            )
            return _row_to_dict(row)

    async def ensure_marketer_bot_defaults(
        self,
        modirateur_id: str,
        *,
        offer_template_ar: str,
        offer_template_en: str,
        design_bot_defaults: Dict[str, Dict[str, str]],
    ) -> None:
        """Create per-language template rows and fill only blank default fields."""
        allowed_columns = (
            "message_start",
            "message_offers",
            "message_invalid_input",
            "message_searching_offers",
            "message_invalid_product_link",
            "message_product_error",
            "name_button_1",
            "name_button_2",
            "name_button_3",
            "name_button_4",
            "name_button_5",
            "message_button_1",
            "message_button_2",
            "message_button_3",
            "message_button_4",
            "message_button_5",
            "name_button_markup_1",
            "name_button_markup_2",
            "name_button_markup_3",
            "message_button_markup_1",
            "message_button_markup_2",
            "message_button_markup_3",
            "img_button_markup_1",
            "img_button_markup_2",
            "img_button_markup_3",
        )

        async with self._pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    '''
                    INSERT INTO "modirateur" (
                        "modirateur_id", "design_text_offer_ar", "design_text_offer_en"
                    )
                    VALUES ($1, $2, $3)
                    ON CONFLICT ("modirateur_id") DO UPDATE SET
                        "design_text_offer_ar" = COALESCE(
                            NULLIF(BTRIM("modirateur"."design_text_offer_ar"), ''),
                            EXCLUDED."design_text_offer_ar"
                        ),
                        "design_text_offer_en" = COALESCE(
                            NULLIF(BTRIM("modirateur"."design_text_offer_en"), ''),
                            EXCLUDED."design_text_offer_en"
                        )
                    ''',
                    modirateur_id,
                    offer_template_ar,
                    offer_template_en,
                )
                for language in ("ar", "en"):
                    defaults = design_bot_defaults.get(language, {})
                    columns = [
                        column for column in allowed_columns if column in defaults
                    ]
                    if not columns:
                        continue
                    columns_sql = ", ".join(f'"{column}"' for column in columns)
                    values_sql = ", ".join(
                        f"${index}" for index in range(1, len(columns) + 3)
                    )
                    updates_sql = ", ".join(
                        f'"{column}" = COALESCE(NULLIF(BTRIM("design_bot"."{column}"), \'\'), EXCLUDED."{column}")'
                        for column in columns
                    )
                    await conn.execute(
                        f'''
                        INSERT INTO "design_bot" (
                            "modirateur_id", "language", {columns_sql}
                        )
                        VALUES ({values_sql})
                        ON CONFLICT ("modirateur_id", "language")
                        DO UPDATE SET {updates_sql}
                        ''',
                        modirateur_id,
                        language,
                        *(defaults[column] for column in columns),
                    )

    async def get_design_app(self, modirateur_id: str) -> Optional[Dict[str, Any]]:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                'SELECT * FROM "design_app" WHERE "modirateur_id" = $1 LIMIT 1',
                modirateur_id,
            )
            return _row_to_dict(row)

    # ── Country-scoped Coupons (coupons) ──────────────────────────────────────

    async def list_coupons(self, country: str) -> List[Dict[str, Any]]:
        country_code = (country or "").strip().upper()
        if not country_code:
            return []
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                '''
                SELECT "code_value", "code_1", "code_2", "code_3", "country"
                FROM "coupons"
                WHERE $1 = ANY(
                    string_to_array(
                        replace(upper(COALESCE("country", '')), ' ', ''),
                        ','
                    )
                )
                ''',
                country_code,
            )
            return [dict(r) for r in rows]

    async def list_coupons_for_marketer_and_country(
        self,
        modirateur_id: str,
        country: str,
    ) -> List[Dict[str, Any]]:
        """Return all coupons owned by a marketer and explicitly assigned to a country."""
        country_code = (country or "").strip().upper()
        marketer_id = (modirateur_id or "").strip()
        if not country_code or not marketer_id:
            return []
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                '''
                SELECT "modirateur_id", "code_value", "code_1", "code_2", "code_3", "country"
                FROM "coupons"
                WHERE "modirateur_id" = $1
                  AND $2 = ANY(
                      string_to_array(
                          replace(upper(COALESCE("country", '')), ' ', ''),
                          ','
                      )
                  )
                ORDER BY "code_value"
                ''',
                marketer_id,
                country_code,
            )
            return [dict(r) for r in rows]

    async def list_coupons_for_marketer(
        self,
        modirateur_id: str,
        country: str,
    ) -> List[Dict[str, Any]]:
        """Return only coded coupons for a marketer's /coupons command."""
        rows = await self.list_coupons_for_marketer_and_country(
            modirateur_id,
            country,
        )
        return [
            row
            for row in rows
            if any(
                (row.get(f"code_{index}") or "").strip()
                for index in range(1, 4)
            )
        ]

    # ── Offer Cards (offers_modinateur) ───────────────────────────────────────

    async def list_offers_for_marketer(
        self,
        modirateur_id: str,
        country: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                '''
                SELECT "id", "modirateur_id", "country", "title",
                       "current_price", "final_price", "Seller_coupon",
                       "observation", "link_offer"
                FROM "offers_modinateur"
                WHERE "modirateur_id" = $1
                ORDER BY "id" DESC
                ''',
                modirateur_id,
            )
        offers = [dict(r) for r in rows]
        if country:
            offers = [o for o in offers if matches_country_list(o.get("country"), country)]
        return offers

    async def list_offer_ids_for_marketer(
        self,
        modirateur_id: str,
        country: str,
    ) -> List[int]:
        """Return only country-eligible offer IDs, filtered in PostgreSQL."""
        country_code = (country or "").strip().upper()
        if not country_code:
            return []
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                '''
                SELECT o."id"
                FROM "offers_modinateur" AS o
                WHERE o."modirateur_id" = $1
                  AND EXISTS (
                      SELECT 1
                      FROM unnest(
                          string_to_array(COALESCE(o."country", ''), ',')
                      ) AS country_codes(code)
                      WHERE UPPER(BTRIM(country_codes.code)) IN ($2, 'ALL')
                  )
                ORDER BY o."id" ASC
                ''',
                modirateur_id,
                country_code,
            )
        return [int(row["id"]) for row in rows]

    async def get_offer_by_id(
        self,
        offer_id: int,
        modirateur_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        async with self._pool.acquire() as conn:
            if modirateur_id:
                row = await conn.fetchrow(
                    '''
                    SELECT "id", "modirateur_id", "country", "title",
                           "current_price", "final_price", "Seller_coupon",
                           "observation", "link_offer"
                    FROM "offers_modinateur"
                    WHERE "id" = $1 AND "modirateur_id" = $2
                    LIMIT 1
                    ''',
                    offer_id,
                    modirateur_id,
                )
            else:
                row = await conn.fetchrow(
                    '''
                    SELECT "id", "modirateur_id", "country", "title",
                           "current_price", "final_price", "Seller_coupon",
                           "observation", "link_offer"
                    FROM "offers_modinateur"
                    WHERE "id" = $1
                    LIMIT 1
                    ''',
                    offer_id,
                )
            return _row_to_dict(row)

    async def set_app_offer_favorite(
        self,
        *,
        offer_id: int,
        modirateur_id: str,
        android_id: str,
        is_favorite: bool,
    ) -> Optional[Dict[str, Any]]:
        """Set one installation's favorite state and adjust the offer count once."""
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                offer = await conn.fetchrow(
                    '''
                    SELECT "id"
                    FROM "offers_modinateur"
                    WHERE "id" = $1 AND "modirateur_id" = $2
                    FOR UPDATE
                    ''',
                    offer_id,
                    modirateur_id,
                )
                if offer is None:
                    return None

                if is_favorite:
                    changed = await conn.fetchval(
                        '''
                        INSERT INTO "app_offer_favorites" (
                            "modirateur_id", "android_id", "offer_id"
                        )
                        VALUES ($1, $2, $3)
                        ON CONFLICT ("modirateur_id", "android_id", "offer_id")
                        DO NOTHING
                        RETURNING TRUE
                        ''',
                        modirateur_id,
                        android_id,
                        offer_id,
                    )
                    if changed:
                        await conn.execute(
                            '''
                            UPDATE "offers_modinateur"
                            SET "favorit" = COALESCE("favorit", 0) + 1
                            WHERE "id" = $1 AND "modirateur_id" = $2
                            ''',
                            offer_id,
                            modirateur_id,
                        )
                else:
                    changed = await conn.fetchval(
                        '''
                        DELETE FROM "app_offer_favorites"
                        WHERE "modirateur_id" = $1 AND "android_id" = $2 AND "offer_id" = $3
                        RETURNING TRUE
                        ''',
                        modirateur_id,
                        android_id,
                        offer_id,
                    )
                    if changed:
                        await conn.execute(
                            '''
                            UPDATE "offers_modinateur"
                            SET "favorit" = GREATEST(COALESCE("favorit", 0) - 1, 0)
                            WHERE "id" = $1 AND "modirateur_id" = $2
                            ''',
                            offer_id,
                            modirateur_id,
                        )

                count = await conn.fetchval(
                    '''
                    SELECT COALESCE("favorit", 0)
                    FROM "offers_modinateur"
                    WHERE "id" = $1 AND "modirateur_id" = $2
                    ''',
                    offer_id,
                    modirateur_id,
                )

        return {
            "is_favorite": is_favorite,
            "changed": bool(changed),
            "favorit": int(count or 0),
        }

    # ── Telegram Bot Users (users_bot) ────────────────────────────────────────
    # Composite key (modirateur_id, user_id): same Telegram user can use multiple bots independently.

    async def get_bot_user(
        self,
        modirateur_id: str,
        user_id: str,
    ) -> Optional[Dict[str, Any]]:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                '''
                SELECT * FROM "users_bot"
                WHERE "modirateur_id" = $1 AND "user_id" = $2
                LIMIT 1
                ''',
                modirateur_id,
                str(user_id),
            )
            return _row_to_dict(row)

    async def upsert_bot_user(
        self,
        modirateur_id: str,
        user_id: str,
        user_name: str,
        language: str,
        country: str,
    ) -> Dict[str, Any]:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                '''
                INSERT INTO "users_bot" (
                    "modirateur_id", "user_id", "user_name", "language", "country",
                    "request_today", "request_lastday", "request_thismonth", "requests_lastmonth"
                )
                VALUES ($1, $2, $3, $4, $5, 0, 0, 0, 0)
                ON CONFLICT ("modirateur_id", "user_id")
                DO UPDATE SET
                    "user_name" = EXCLUDED."user_name",
                    "language" = EXCLUDED."language",
                    "country" = EXCLUDED."country"
                RETURNING *
                ''',
                modirateur_id,
                str(user_id),
                user_name,
                language.lower(),
                country.upper(),
            )
            return dict(row)

    async def increment_bot_user_requests(
        self,
        modirateur_id: str,
        user_id: str,
        user_name: str = "",
        language: str = "ar",
        country: str = "DZ",
    ) -> Optional[Dict[str, Any]]:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                '''
                INSERT INTO "users_bot" (
                    "modirateur_id", "user_id", "user_name", "language", "country",
                    "request_today", "request_lastday", "request_thismonth", "requests_lastmonth"
                )
                VALUES ($1, $2, $3, $4, $5, 1, 0, 1, 0)
                ON CONFLICT ("modirateur_id", "user_id")
                DO UPDATE SET
                    "request_today" = COALESCE("users_bot"."request_today", 0) + 1,
                    "request_thismonth" = COALESCE("users_bot"."request_thismonth", 0) + 1
                RETURNING *
                ''',
                modirateur_id,
                str(user_id),
                user_name,
                language.lower(),
                country.upper(),
            )
            return _row_to_dict(row)

    # ── Mobile App Users (users_app) ──────────────────────────────────────────
    # One current record per android_id; switching to another marketer's app updates modirateur_id.

    async def get_app_user(self, android_id: str) -> Optional[Dict[str, Any]]:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                'SELECT * FROM "users_app" WHERE "android_id" = $1 LIMIT 1',
                android_id,
            )
            return _row_to_dict(row)

    async def restore_app_user_profile(
        self, modirateur_id: str, android_id: str
    ) -> Optional[Dict[str, Any]]:
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                current = await conn.fetchrow(
                    '''
                    SELECT *
                    FROM "users_app"
                    WHERE "modirateur_id" = $1 AND "android_id" = $2
                    LIMIT 1
                    ''',
                    modirateur_id,
                    android_id,
                )
                if current:
                    return dict(current)

                source = await conn.fetchrow(
                    '''
                    SELECT "user_name", "language", "country"
                    FROM "users_app"
                    WHERE "android_id" = $1
                    ORDER BY "modirateur_id"
                    LIMIT 1
                    ''',
                    android_id,
                )
                if not source:
                    return None

                restored = await conn.fetchrow(
                    '''
                    INSERT INTO "users_app" (
                        "modirateur_id", "user_name", "android_id", "language", "country",
                        "request_today", "request_lastday", "request_thismonth", "requests_lastmonth"
                    )
                    VALUES ($1, $2, $3, $4, $5, 0, 0, 0, 0)
                    ON CONFLICT ("modirateur_id", "android_id") DO NOTHING
                    RETURNING *
                    ''',
                    modirateur_id,
                    source["user_name"],
                    android_id,
                    source["language"],
                    source["country"],
                )
                if restored:
                    return dict(restored)

                current = await conn.fetchrow(
                    '''
                    SELECT *
                    FROM "users_app"
                    WHERE "modirateur_id" = $1 AND "android_id" = $2
                    LIMIT 1
                    ''',
                    modirateur_id,
                    android_id,
                )
                return _row_to_dict(current)

    async def upsert_app_user(
        self,
        modirateur_id: str,
        android_id: str,
        user_name: str,
        language: str,
        country: str,
    ) -> Dict[str, Any]:
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                # Profile fields follow the installation; request counters stay per marketer.
                await conn.execute(
                    '''
                    UPDATE "users_app"
                    SET "user_name" = $2, "language" = $3, "country" = $4
                    WHERE "android_id" = $1
                    ''',
                    android_id,
                    user_name,
                    language.lower(),
                    country.upper(),
                )
                row = await conn.fetchrow(
                    '''
                    INSERT INTO "users_app" (
                        "modirateur_id", "user_name", "android_id", "language", "country",
                        "request_today", "request_lastday", "request_thismonth", "requests_lastmonth"
                    )
                    VALUES ($1, $2, $3, $4, $5, 0, 0, 0, 0)
                    ON CONFLICT ("modirateur_id", "android_id")
                    DO UPDATE SET
                        "user_name" = EXCLUDED."user_name",
                        "language" = EXCLUDED."language",
                        "country" = EXCLUDED."country"
                    RETURNING *
                    ''',
                    modirateur_id,
                    user_name,
                    android_id,
                    language.lower(),
                    country.upper(),
                )
                return dict(row)

    async def increment_app_user_requests(
        self,
        modirateur_id: str,
        android_id: str,
        user_name: str = "",
        language: str = "ar",
        country: str = "DZ",
    ) -> Optional[Dict[str, Any]]:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                '''
                INSERT INTO "users_app" (
                    "modirateur_id", "user_name", "android_id", "language", "country",
                    "request_today", "request_lastday", "request_thismonth", "requests_lastmonth"
                )
                VALUES ($1, $2, $3, $4, $5, 1, 0, 1, 0)
                ON CONFLICT ("modirateur_id", "android_id")
                DO UPDATE SET
                    "request_today" = COALESCE("users_app"."request_today", 0) + 1,
                    "request_thismonth" = COALESCE("users_app"."request_thismonth", 0) + 1
                RETURNING *
                ''',
                modirateur_id,
                user_name,
                android_id,
                language.lower(),
                country.upper(),
            )
            return _row_to_dict(row)

    # ── Request Counter Rollovers (Section 21) ────────────────────────────────

    async def rollover_daily_counters(self) -> Dict[str, int]:
        """Copy request_today -> request_lastday and reset request_today to 0."""
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                bot_res = await conn.execute(
                    '''
                    UPDATE "users_bot"
                    SET "request_lastday" = COALESCE("request_today", 0),
                        "request_today" = 0
                    '''
                )
                app_res = await conn.execute(
                    '''
                    UPDATE "users_app"
                    SET "request_lastday" = COALESCE("request_today", 0),
                        "request_today" = 0
                    '''
                )
        return {
            "users_bot_updated": int(bot_res.split()[-1]) if bot_res else 0,
            "users_app_updated": int(app_res.split()[-1]) if app_res else 0,
        }

    async def rollover_monthly_counters(self) -> Dict[str, int]:
        """Copy request_thismonth -> requests_lastmonth and reset request_thismonth to 0."""
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                bot_res = await conn.execute(
                    '''
                    UPDATE "users_bot"
                    SET "requests_lastmonth" = COALESCE("request_thismonth", 0),
                        "request_thismonth" = 0
                    '''
                )
                app_res = await conn.execute(
                    '''
                    UPDATE "users_app"
                    SET "requests_lastmonth" = COALESCE("request_thismonth", 0),
                        "request_thismonth" = 0
                    '''
                )
        return {
            "users_bot_updated": int(bot_res.split()[-1]) if bot_res else 0,
            "users_app_updated": int(app_res.split()[-1]) if app_res else 0,
        }

    async def ensure_default_marketer_exists(self) -> bool:
        """Check whether default fallback marketer '00000' exists."""
        row = await self.get_marketer(DEFAULT_MODIRATEUR_ID)
        return row is not None
