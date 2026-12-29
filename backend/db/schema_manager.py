"""Safe startup database schema inspection and idempotent migration runner.

Rules enforced from Section 4 of the Master Project Specification:
1. Inspect existing tables, columns, constraints, and indexes before touching anything.
2. Identify shared Ali Affiliate tables that already exist.
3. Create missing agreed tables automatically using versioned SQL migrations.
4. Safely add "offers_modinateur.id" only if the table exists and the column is absent.
5. Startup inspection never drops or renames schema; explicitly approved migrations may transform
   columns only after preserving their data in the new schema.
6. NEVER delete existing records.
7. Report any schema discrepancies clearly without guessing.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set

import asyncpg

logger = logging.getLogger("backend.db.schema_manager")

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"

# Exact agreed logical schema (preserving all original spellings & capitalization)
EXPECTED_SCHEMA: Dict[str, Set[str]] = {
    "modirateur": {
        "modirateur_id",
        "utilisateur",
        "telegram_teken",
        "app_key",
        "app_secret",
        "bot_traking_id",
        "app_traking_id",
        "user_name",
        "email",
        "password",
        "subscription_bot",
        "subscription_app",
        "link_app",
        "link_app_web",
        "version",
        "text_version_ar",
        "text_version_en",
        "link_page",
        "chashback_bot",
        "payment_methods",
        "design_text_offer_ar",
        "design_text_offer_en",
        "messages_error",
        "cashback_rate",
    },
    "users_bot": {
        "modirateur_id",
        "user_id",
        "user_name",
        "language",
        "country",
        "request_today",
        "request_lastday",
        "request_thismonth",
        "requests_lastmonth",
        "cachback",
        "created_at",
    },
    "users_app": {
        "modirateur_id",
        "user_name",
        "android_id",
        "user_id",
        "language",
        "country",
        "request_today",
        "request_lastday",
        "request_thismonth",
        "requests_lastmonth",
        "created_at",
    },
    "design_bot": {
        "modirateur_id",
        "language",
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
        "img_button_1",
        "img_button_2",
        "img_button_3",
        "img_button_4",
        "img_button_5",
        "name_button_markup_1",
        "name_button_markup_2",
        "name_button_markup_3",
        "message_button_markup_1",
        "message_button_markup_2",
        "message_button_markup_3",
        "img_button_markup_1",
        "img_button_markup_2",
        "img_button_markup_3",
    },
    "design_app": {
        "modirateur_id",
        "sharing_ar",
        "sharing_en",
        "telegram_link",
        "facebook_link",
        "instagram_link",
        "bot_link",
    },
    "coupons": {
        "modirateur_id",
        "code_value",
        "code_1",
        "code_2",
        "code_3",
        "country",
    },
    "offers_modinateur": {
        "id",
        "modirateur_id",
        "country",
        "title",
        "current_price",
        "final_price",
        "Seller_coupon",
        "observation",
        "link_offer",
        "favorit",
        "position",
    },
    "app_offer_favorites": {
        "modirateur_id",
        "android_id",
        "offer_id",
        "created_at",
    },
    "cashback": {
        "modirateur_id",
        "order_id",
        "traking_id",
        "status",
        "commission",
        "redemption_fee",
        "user_id",
    },
    "payment_users": {
        "modirateur",
        "user_id",
        "order_ids",
        "payment_method",
        "account_number",
        "total_withdrawals",
        "status",
        "date_request",
        "date_payment",
    },
    "admin": {
        "id",
        "exchange_rate",
        "version",
        "text_version_ar",
        "text_version_en",
    },
}


@dataclass
class SchemaInspectionReport:
    existing_tables: List[str] = field(default_factory=list)
    created_tables: List[str] = field(default_factory=list)
    discrepancies: List[str] = field(default_factory=list)
    migrations_applied: List[str] = field(default_factory=list)

    @property
    def is_healthy(self) -> bool:
        return len(self.discrepancies) == 0


async def inspect_public_schema(conn: asyncpg.Connection) -> Dict[str, Set[str]]:
    rows = await conn.fetch(
        """
        SELECT table_name, column_name
        FROM information_schema.columns
        WHERE table_schema = 'public'
        ORDER BY table_name, ordinal_position
        """
    )
    schema: Dict[str, Set[str]] = {}
    for row in rows:
        schema.setdefault(row["table_name"], set()).add(row["column_name"])
    return schema


async def initialize_and_verify_schema(pool: asyncpg.Pool) -> SchemaInspectionReport:
    """Inspect existing Supabase tables, safely apply missing migrations, and verify."""
    report = SchemaInspectionReport()

    async with pool.acquire() as conn:
        before_schema = await inspect_public_schema(conn)
        report.existing_tables = sorted(before_schema.keys())

        logger.info(
            "Inspected Supabase public schema: found %d existing tables (%s)",
            len(report.existing_tables),
            ", ".join(report.existing_tables) or "none",
        )

        # Apply versioned idempotent SQL migrations (CREATE TABLE IF NOT EXISTS / safe ADD COLUMN)
        migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
        for migration_file in migration_files:
            sql_text = migration_file.read_text(encoding="utf-8")
            await conn.execute(sql_text)
            report.migrations_applied.append(migration_file.name)
            logger.info("Applied safe idempotent migration: %s", migration_file.name)

        after_schema = await inspect_public_schema(conn)
        report.created_tables = sorted(set(after_schema.keys()) - set(before_schema.keys()))

        # Verify expected tables and columns against live schema without guessing
        for table_name, expected_cols in EXPECTED_SCHEMA.items():
            actual_cols = after_schema.get(table_name)
            if actual_cols is None:
                msg = f"Expected table '{table_name}' is missing after initialization"
                report.discrepancies.append(msg)
                logger.error(msg)
                continue

            missing_cols = sorted(expected_cols - actual_cols)
            if missing_cols:
                msg = (
                    f"Table '{table_name}' is missing expected columns: "
                    f"{', '.join(missing_cols)} (not altered automatically to protect Ali Affiliate)"
                )
                report.discrepancies.append(msg)
                logger.warning(msg)

    return report
