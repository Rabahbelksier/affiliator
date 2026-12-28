"""Async PostgreSQL repositories for all shared Ali Affiliate & platform tables."""

from __future__ import annotations

import logging
import secrets
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional

import asyncpg

from backend.config import ALGIERS_TZ, DEFAULT_MODIRATEUR_ID
from backend.services.money import parse_money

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


def _random_ten_digit_app_user_id() -> str:
    """Generate a 10-digit app user ID, excluding leading-zero values."""
    return str(secrets.randbelow(9_000_000_000) + 1_000_000_000)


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

    async def append_marketer_api_error(
        self, modirateur_id: str, error_message: str
    ) -> Optional[str]:
        error_line = (error_message or "").replace("\r", " ").replace("\n", " ").strip()
        if not error_line:
            return
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                current = await conn.fetchrow(
                    '''
                    SELECT "messages_error"
                    FROM "modirateur"
                    WHERE "modirateur_id" = $1
                    FOR UPDATE
                    ''',
                    modirateur_id,
                )
                if not current:
                    return None

                lines: list[str] = []
                seen: set[str] = set()
                existing_errors = str(current["messages_error"] or "").splitlines()
                for line in [*existing_errors, error_line]:
                    clean_line = line.strip()
                    key = " ".join(clean_line.split()).casefold()
                    if not clean_line or key in seen:
                        continue
                    seen.add(key)
                    lines.append(clean_line)

                updated_log = "\n".join(lines) or None
                row = await conn.fetchrow(
                    '''
                    UPDATE "modirateur"
                    SET "messages_error" = $2
                    WHERE "modirateur_id" = $1
                    RETURNING "messages_error"
                    ''',
                    modirateur_id,
                    updated_log,
                )
                return str(row["messages_error"]) if row and row["messages_error"] else None

    async def clear_marketer_tracking_id_errors(
        self, modirateur_id: str
    ) -> Optional[str]:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                '''
                UPDATE "modirateur"
                SET "messages_error" = NULLIF(
                    array_to_string(
                        ARRAY(
                            SELECT error_line
                            FROM unnest(
                                string_to_array(
                                    COALESCE("messages_error", ''),
                                    E'\\n'
                                )
                            ) AS error_lines(error_line)
                            WHERE POSITION(
                                'trackingid input parameter error'
                                IN LOWER(error_line)
                            ) = 0
                        ),
                        E'\\n'
                    ),
                    ''
                )
                WHERE "modirateur_id" = $1
                RETURNING "messages_error"
                ''',
                modirateur_id,
            )
            return str(row["messages_error"]) if row and row["messages_error"] else None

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
        replace_matching_design_bot_defaults: Optional[Dict[str, Dict[str, str]]] = None,
    ) -> None:
        """Create per-language template rows, fill blanks, and upgrade exact old defaults."""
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
                    for column, previous_value in (
                        (replace_matching_design_bot_defaults or {})
                        .get(language, {})
                        .items()
                    ):
                        if column not in columns:
                            continue
                        await conn.execute(
                            f'''
                            UPDATE "design_bot"
                            SET "{column}" = $3
                            WHERE "modirateur_id" = $1
                              AND "language" = $2
                              AND BTRIM(COALESCE("{column}", '')) = $4
                            ''',
                            modirateur_id,
                            language,
                            defaults[column],
                            previous_value,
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
        *,
        order_by_position: bool = False,
    ) -> List[Dict[str, Any]]:
        order_clause = (
            '"position" DESC NULLS LAST, "id" ASC'
            if order_by_position
            else '"id" DESC'
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                f'''
                SELECT "id", "modirateur_id", "country", "title",
                       "current_price", "final_price", "Seller_coupon",
                       "observation", "link_offer"
                FROM "offers_modinateur"
                WHERE "modirateur_id" = $1
                ORDER BY {order_clause}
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
                ORDER BY o."position" DESC NULLS LAST, o."id" ASC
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
                    "request_today", "request_lastday", "request_thismonth", "requests_lastmonth",
                    "created_at"
                )
                VALUES ($1, $2, $3, $4, $5, 0, 0, 0, 0, $6)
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
                datetime.now(ALGIERS_TZ),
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
                    "request_today", "request_lastday", "request_thismonth", "requests_lastmonth",
                    "created_at"
                )
                VALUES ($1, $2, $3, $4, $5, 1, 0, 1, 0, $6)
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
                datetime.now(ALGIERS_TZ),
            )
            return _row_to_dict(row)

    async def set_bot_user_cashback(
        self, modirateur_id: str, user_id: str, enabled: bool
    ) -> bool:
        async with self._pool.acquire() as conn:
            result = await conn.execute(
                '''
                UPDATE "users_bot"
                SET "cachback" = $3
                WHERE "modirateur_id" = $1 AND "user_id" = $2
                ''',
                modirateur_id,
                str(user_id),
                "on" if enabled else "off",
            )
            return result.endswith("1")

    async def claim_cashback_order(
        self,
        modirateur_id: str,
        order_id: str,
        user_id: str,
        expected_tracking_id: str,
    ) -> Dict[str, Any]:
        """Associate a pending marketer order with one Telegram user atomically."""
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    '''
                    SELECT ctid AS "_row_ctid", *
                    FROM "cashback"
                    WHERE "modirateur_id" = $1 AND "order_id" = $2
                    ORDER BY ctid
                    LIMIT 1
                    FOR UPDATE
                    ''',
                    modirateur_id,
                    order_id,
                )
                if row is None:
                    return {"result": "missing"}

                result = dict(row)
                stored_tracking_id = str(result.get("traking_id") or "").strip()
                expected_tracking = str(expected_tracking_id or "").strip()
                if not expected_tracking or stored_tracking_id != expected_tracking:
                    return {"result": "wrong_tracking", "order": result}
                current_user_id = str(result.get("user_id") or "").strip()
                status = str(result.get("status") or "").strip().lower()
                if status != "pending":
                    return {"result": "not_pending", "order": result}
                if current_user_id == str(user_id):
                    return {"result": "already_claimed", "order": result}
                if current_user_id:
                    return {"result": "claimed_by_other", "order": result}
                if status == "pending" and not current_user_id:
                    claimed = await conn.fetchrow(
                        '''
                        UPDATE "cashback"
                        SET "user_id" = $1
                        WHERE ctid = $2
                          AND LOWER(BTRIM(COALESCE("status", ''))) = 'pending'
                          AND BTRIM(COALESCE("user_id", '')) = ''
                        RETURNING *
                        ''',
                        str(user_id),
                        result["_row_ctid"],
                    )
                    if claimed:
                        return {"result": "claimed", "order": dict(claimed)}
                    refreshed = await conn.fetchrow(
                        'SELECT * FROM "cashback" WHERE ctid = $1',
                        result["_row_ctid"],
                    )
                    refreshed_row = _row_to_dict(refreshed) or result
                    if str(refreshed_row.get("user_id") or "").strip() == str(user_id):
                        return {"result": "already_claimed", "order": refreshed_row}
                    return {"result": "claimed_by_other", "order": refreshed_row}
                return {"result": "not_pending", "order": result}

    async def get_cashback_account_data(
        self, modirateur_id: str, user_id: str
    ) -> Dict[str, List[Dict[str, Any]]]:
        async with self._pool.acquire() as conn:
            cashback_rows = await conn.fetch(
                '''
                SELECT "order_id", "status", "redemption_fee", "user_id"
                FROM "cashback"
                WHERE "modirateur_id" = $1
                  AND "user_id" = $2
                  AND LOWER(BTRIM(COALESCE("status", ''))) IN ('pending', 'processing')
                ''',
                modirateur_id,
                str(user_id),
            )
            payment_rows = await conn.fetch(
                '''
                SELECT "order_ids", "payment_method", "account_number",
                       "total_withdrawals", "status", "date_request", "date_payment"
                FROM "payment_users"
                WHERE "modirateur" = $1 AND "user_id" = $2
                ORDER BY "date_request" DESC NULLS LAST
                ''',
                modirateur_id,
                str(user_id),
            )
            return {
                "cashback": [dict(row) for row in cashback_rows],
                "payments": [dict(row) for row in payment_rows],
            }

    async def get_admin_exchange_rate(self) -> Optional[Decimal]:
        async with self._pool.acquire() as conn:
            value = await conn.fetchval(
                'SELECT "exchange_rate" FROM "admin" WHERE "id" = 1 LIMIT 1'
            )
            if value is None:
                return None
            rate = parse_money(value)
            return rate if rate > 0 else None

    async def get_admin_app_update_settings(self) -> Optional[Dict[str, Any]]:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                '''
                SELECT "version", "text_version_ar", "text_version_en"
                FROM "admin"
                WHERE "id" = 1
                LIMIT 1
                '''
            )
            return _row_to_dict(row)

    async def create_or_retry_cashback_withdrawal(
        self,
        *,
        modirateur_id: str,
        user_id: str,
        payment_method: str,
        account_number: str,
        minimum_usd: Decimal = Decimal("5"),
    ) -> Dict[str, Any]:
        """Create a withdrawal or reuse the user's cancelled row without double counting."""
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                pending = await conn.fetchrow(
                    '''
                    SELECT ctid::text AS "_row_ctid"
                    FROM "payment_users"
                    WHERE "modirateur" = $1 AND "user_id" = $2
                      AND LOWER(BTRIM(COALESCE("status", ''))) = 'pending'
                    ORDER BY "date_request" DESC NULLS LAST
                    LIMIT 1
                    FOR UPDATE
                    ''',
                    modirateur_id,
                    str(user_id),
                )
                if pending:
                    return {"status": "already_pending"}

                cancelled_rows = await conn.fetch(
                    '''
                    SELECT ctid AS "_row_ctid", *
                    FROM "payment_users"
                    WHERE "modirateur" = $1 AND "user_id" = $2
                      AND LOWER(BTRIM(COALESCE("status", ''))) = 'cancellation'
                    ORDER BY "date_request" DESC NULLS LAST
                    FOR UPDATE
                    ''',
                    modirateur_id,
                    str(user_id),
                )
                current_orders = await conn.fetch(
                    '''
                    SELECT ctid::text AS "_row_ctid", "order_id", "redemption_fee"
                    FROM "cashback"
                    WHERE "modirateur_id" = $1 AND "user_id" = $2
                      AND LOWER(BTRIM(COALESCE("status", ''))) = 'processing'
                    ORDER BY ctid
                    FOR UPDATE
                    ''',
                    modirateur_id,
                    str(user_id),
                )

                exchange_rate_value = await conn.fetchval(
                    'SELECT "exchange_rate" FROM "admin" WHERE "id" = 1 LIMIT 1'
                )
                exchange_rate = parse_money(exchange_rate_value)
                prior_order_ids = []
                prior_usd = Decimal("0")
                seen_cancelled_order_sets = set()
                cancelled_rows_to_update = []
                for cancelled_row in cancelled_rows:
                    cancelled = dict(cancelled_row)
                    row_order_ids = [
                        part.strip()
                        for part in str(cancelled.get("order_ids") or "").split(",")
                        if part.strip()
                    ]
                    order_set = frozenset(row_order_ids)
                    duplicate_key = (
                        ("orders", order_set)
                        if order_set
                        else (
                            "empty",
                            str(cancelled.get("payment_method") or "").strip().lower(),
                            str(cancelled.get("total_withdrawals") or "").strip(),
                            str(cancelled.get("date_request") or "").strip(),
                        )
                    )
                    for order_id in row_order_ids:
                        if order_id not in prior_order_ids:
                            prior_order_ids.append(order_id)

                    # Legacy duplicate cancellation rows can describe one logical
                    # withdrawal. Count each distinct set of orders only once.
                    if duplicate_key in seen_cancelled_order_sets:
                        cancelled_rows_to_update.append(cancelled)
                        continue
                    seen_cancelled_order_sets.add(duplicate_key)
                    prior_amount = parse_money(cancelled.get("total_withdrawals"))
                    if str(cancelled.get("payment_method") or "").lower() == "baridimob":
                        if exchange_rate <= 0:
                            return {"status": "exchange_rate_missing"}
                        prior_amount_usd = prior_amount / exchange_rate
                    else:
                        prior_amount_usd = prior_amount
                    prior_usd += prior_amount_usd
                    cancelled_rows_to_update.append(cancelled)

                included_ids = list(dict.fromkeys(prior_order_ids))
                prior_id_set = set(included_ids)
                new_amount_usd = Decimal("0")
                for row in current_orders:
                    order_id = str(row.get("order_id") or "").strip()
                    if order_id and order_id not in prior_id_set:
                        included_ids.append(order_id)
                        prior_id_set.add(order_id)
                        new_amount_usd += parse_money(row.get("redemption_fee"))

                total_usd = (prior_usd + new_amount_usd).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                if not included_ids or total_usd < minimum_usd:
                    return {
                        "status": "below_minimum",
                        "total_usd": total_usd,
                    }

                if payment_method == "baridimob":
                    if exchange_rate <= 0:
                        return {"status": "exchange_rate_missing"}
                    amount_to_store = (total_usd * exchange_rate).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                else:
                    amount_to_store = total_usd

                order_ids_value = ",".join(included_ids)
                request_date = datetime.now(ALGIERS_TZ)
                if cancelled_rows_to_update:
                    survivor = cancelled_rows_to_update[0]
                    await conn.execute(
                        '''
                        UPDATE "payment_users"
                        SET "order_ids" = $1,
                            "payment_method" = $2,
                            "account_number" = $3,
                            "total_withdrawals" = $4,
                            "status" = 'pending',
                            "date_request" = $5,
                            "date_payment" = NULL
                        WHERE ctid = $6
                        ''',
                        order_ids_value,
                        payment_method,
                        account_number,
                        amount_to_store,
                        request_date,
                        survivor["_row_ctid"],
                    )
                    for duplicate in cancelled_rows_to_update[1:]:
                        await conn.execute(
                            'DELETE FROM "payment_users" WHERE ctid = $1',
                            duplicate["_row_ctid"],
                        )
                else:
                    await conn.execute(
                        '''
                        INSERT INTO "payment_users" (
                            "modirateur", "user_id", "order_ids", "payment_method",
                            "account_number", "total_withdrawals", "status",
                            "date_request", "date_payment"
                        )
                        VALUES ($1, $2, $3, $4, $5, $6, 'pending', $7, NULL)
                        ''',
                        modirateur_id,
                        str(user_id),
                        order_ids_value,
                        payment_method,
                        account_number,
                        amount_to_store,
                        request_date,
                    )

                newly_processed_ids = [
                    str(row.get("order_id") or "").strip()
                    for row in current_orders
                    if str(row.get("order_id") or "").strip()
                    and str(row.get("order_id") or "").strip() not in set(prior_order_ids)
                ]
                if newly_processed_ids:
                    await conn.execute(
                        '''
                        UPDATE "cashback"
                        SET "status" = 'processed'
                        WHERE "modirateur_id" = $1
                          AND "user_id" = $2
                          AND "order_id" = ANY($3::text[])
                          AND LOWER(BTRIM(COALESCE("status", ''))) = 'processing'
                        ''',
                        modirateur_id,
                        str(user_id),
                        newly_processed_ids,
                    )

                return {
                    "status": "created",
                    "total_usd": total_usd,
                    "stored_amount": amount_to_store,
                    "currency": "DZD" if payment_method == "baridimob" else "USD",
                    "order_ids": included_ids,
                    "reused_cancelled_row": bool(cancelled_rows_to_update),
                    "reused_cancelled_rows": len(cancelled_rows_to_update),
                }

    # ── Mobile App Users (users_app) ──────────────────────────────────────────
    # One current record per android_id; switching to another marketer's app updates modirateur_id.

    async def _generate_unique_app_user_id(self, conn: asyncpg.Connection) -> Any:
        # Serialize ID allocation across backend processes, then check the whole table.
        await conn.execute("SELECT pg_advisory_xact_lock(734205183::bigint)")
        column_type = await conn.fetchval(
            '''
            SELECT "data_type"
            FROM information_schema.columns
            WHERE "table_schema" = current_schema()
              AND "table_name" = 'users_app'
              AND "column_name" = 'user_id'
            '''
        )
        if column_type in {"text", "character varying", "character"}:
            as_column_value = str
        elif column_type == "bigint":
            as_column_value = int
        elif column_type in {"numeric", "decimal"}:
            as_column_value = Decimal
        else:
            raise RuntimeError(
                "users_app.user_id must use a text, bigint, or numeric column"
            )

        for _ in range(128):
            candidate = _random_ten_digit_app_user_id()
            exists = await conn.fetchval(
                'SELECT EXISTS (SELECT 1 FROM "users_app" WHERE "user_id"::text = $1)',
                candidate,
            )
            if not exists:
                return as_column_value(candidate)
        raise RuntimeError("Could not allocate a unique 10-digit app user ID")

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
                    SELECT "user_name", "user_id", "language", "country"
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
                        "modirateur_id", "user_name", "android_id", "user_id",
                        "language", "country", "request_today", "request_lastday",
                        "request_thismonth", "requests_lastmonth", "created_at"
                    )
                    VALUES ($1, $2, $3, $4, $5, $6, 0, 0, 0, 0, $7)
                    ON CONFLICT ("modirateur_id", "android_id") DO NOTHING
                    RETURNING *
                    ''',
                    modirateur_id,
                    source["user_name"],
                    android_id,
                    (
                        source["user_id"]
                        if source["user_id"] is not None
                        else await self._generate_unique_app_user_id(conn)
                    ),
                    source["language"],
                    source["country"],
                    datetime.now(ALGIERS_TZ),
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
                existing = await conn.fetchrow(
                    '''
                    SELECT *
                    FROM "users_app"
                    WHERE "modirateur_id" = $1 AND "android_id" = $2
                    LIMIT 1
                    ''',
                    modirateur_id,
                    android_id,
                )
                if existing:
                    return dict(existing)

                row = await conn.fetchrow(
                    '''
                    INSERT INTO "users_app" (
                        "modirateur_id", "user_name", "android_id", "user_id",
                        "language", "country", "request_today", "request_lastday",
                        "request_thismonth", "requests_lastmonth", "created_at"
                    )
                    VALUES ($1, $2, $3, $4, $5, $6, 0, 0, 0, 0, $7)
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
                    await self._generate_unique_app_user_id(conn),
                    language.lower(),
                    country.upper(),
                    datetime.now(ALGIERS_TZ),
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
            async with conn.transaction():
                existing = await conn.fetchrow(
                    '''
                    SELECT *
                    FROM "users_app"
                    WHERE "modirateur_id" = $1 AND "android_id" = $2
                    LIMIT 1
                    ''',
                    modirateur_id,
                    android_id,
                )
                if existing:
                    updated = await conn.fetchrow(
                        '''
                        UPDATE "users_app"
                        SET "request_today" = COALESCE("request_today", 0) + 1,
                            "request_thismonth" = COALESCE("request_thismonth", 0) + 1
                        WHERE "modirateur_id" = $1 AND "android_id" = $2
                        RETURNING *
                        ''',
                        modirateur_id,
                        android_id,
                    )
                    return _row_to_dict(updated)

                row = await conn.fetchrow(
                    '''
                    INSERT INTO "users_app" (
                        "modirateur_id", "user_name", "android_id", "user_id",
                        "language", "country", "request_today", "request_lastday",
                        "request_thismonth", "requests_lastmonth", "created_at"
                    )
                    VALUES ($1, $2, $3, $4, $5, $6, 1, 0, 1, 0, $7)
                    ON CONFLICT ("modirateur_id", "android_id")
                    DO UPDATE SET
                        "request_today" = COALESCE("users_app"."request_today", 0) + 1,
                        "request_thismonth" = COALESCE("users_app"."request_thismonth", 0) + 1
                    RETURNING *
                    ''',
                    modirateur_id,
                    user_name,
                    android_id,
                    await self._generate_unique_app_user_id(conn),
                    language.lower(),
                    country.upper(),
                    datetime.now(ALGIERS_TZ),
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
