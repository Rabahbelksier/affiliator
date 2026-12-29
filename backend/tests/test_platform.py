"""Comprehensive Phase 6 test suite covering all 25 required scenarios from Section 25."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qsl
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.config import ALGIERS_TZ, Settings
from backend.db.repositories import (
    PlatformRepository,
    _random_ten_digit_app_user_id,
    matches_country_list,
)
from backend.routers import app_api, health, landing_api
from backend.services.aliexpress_api import AliExpressApiClient, generate_api_signature
from backend.services.cache import PlatformCache
from backend.services.coupons import (
    add_shipping_fee_to_final_price,
    calculate_final_price,
    find_best_coupon_with_code_fallback,
)
from backend.services.currency import currency_for_country
from backend.services.money import calculate_commission_cashback
from backend.services.offer_service import OfferNotFoundError, OfferService
from backend.services.product_service import (
    ApiErrorCollector,
    InvalidAliExpressUrlError,
    ProductService,
    _format_shipping_fee,
)
from backend.services.product_template import product_template_requirements
from backend.services.scheduler import CounterRolloverScheduler
from backend.services.scraper import ExternalScraperService
from backend.services.security import CredentialCipher, hash_password, verify_password
from backend.services.subscription import SubscriptionResolver
from backend.services.template_renderer import (
    DEFAULT_BOT_WELCOME_AR,
    DEFAULT_BOT_WELCOME_EN,
    DEFAULT_BOT_INVALID_INPUT_AR,
    DEFAULT_BOT_INVALID_INPUT_EN,
    DEFAULT_BOT_SEARCHING_OFFERS_AR,
    DEFAULT_BOT_SEARCHING_OFFERS_EN,
    DEFAULT_BOT_INVALID_PRODUCT_LINK_AR,
    DEFAULT_BOT_INVALID_PRODUCT_LINK_EN,
    DEFAULT_BOT_PRODUCT_ERROR_AR,
    DEFAULT_BOT_PRODUCT_ERROR_EN,
    DEFAULT_OFFER_TEMPLATE_AR,
    DEFAULT_OFFER_TEMPLATE_EN,
    DEFAULT_PRODUCT_BOT_TEMPLATE_AR,
    DEFAULT_PRODUCT_BOT_TEMPLATE_EN,
    PREVIOUS_DEFAULT_PRODUCT_DETAILS_BUTTON_AR,
    PREVIOUS_DEFAULT_PRODUCT_DETAILS_BUTTON_EN,
    DEFAULT_PRODUCT_DETAILS_BUTTON_AR,
    DEFAULT_PRODUCT_DETAILS_BUTTON_EN,
    DEFAULT_PRODUCT_DETAILS_BUTTON_NAME_AR,
    DEFAULT_PRODUCT_DETAILS_BUTTON_NAME_EN,
    render_template,
)
from backend.services.url_parser import extract_aliexpress_url, extract_product_id_from_redirect
from backend.telegram_bots.handlers import (
    MarketerBotHandlers,
    build_bot_menu_commands,
    build_configured_inline_buttons,
    build_top_offers_reply_keyboard,
    configure_bot_menu,
    format_marketer_coupons,
    format_telegram_message_with_copyable_codes,
    is_valid_image_url,
)
from backend.telegram_bots.manager import MultiBotManager


# ── In-memory fake repository matching PlatformRepository's exact contract ────


class FakeRepository:
    def __init__(self) -> None:
        future = (datetime.now(ALGIERS_TZ) + timedelta(days=30)).isoformat()
        past = (datetime.now(ALGIERS_TZ) - timedelta(days=5)).isoformat()
        self.marketers: Dict[str, Dict[str, Any]] = {
            "00000": {
                "modirateur_id": "00000",
                "utilisateur": "offres365",
                "telegram_teken": "token_default_00000",
                "app_key": "key_default",
                "app_secret": "secret_default",
                "bot_traking_id": "trk_bot_00000",
                "app_traking_id": "trk_app_00000",
                "user_name": "Default Offres 365",
                "subscription_bot": future,
                "subscription_app": future,
                "link_bot": "https://t.me/legacy_default_bot",
                "link_app": "https://example.com/default.apk",
                "link_app_web": "https://web.example.com/offres365",
                "design_text_offer_ar": "DEFAULT AR {title} {finalPrice} {seller_coupon} {cod_1} {link_offer}",
                "design_text_offer_en": "DEFAULT EN {title} {finalPrice} {seller_coupon} {cod_1} {link_offer}",
            },
            "m1": {
                "modirateur_id": "m1",
                "utilisateur": "rabah",
                "telegram_teken": "token_m1_valid",
                "app_key": "key_m1",
                "app_secret": "secret_m1",
                "bot_traking_id": "trk_bot_m1",
                "app_traking_id": "trk_app_m1",
                "user_name": "Marketer One Deals",
                "subscription_bot": future,
                "subscription_app": future,
                "link_bot": "https://t.me/legacy_m1_bot",
                "link_app": "",  # Missing app link test
                "link_app_web": "https://web.example.com/rabah",
                "design_text_offer_ar": "M1 AR {title} | {price} -> {finalPrice} | Seller:{seller_coupon} | {cod_1} | {link_offer}",
                "design_text_offer_en": "M1 EN {title} | {price} -> {finalPrice} | Seller:{seller_coupon} | {cod_1} | {link_offer}",
            },
            "m2": {
                "modirateur_id": "m2",
                "utilisateur": "marketer-two",
                "telegram_teken": "token_m2_valid",
                "app_key": "key_m2",
                "app_secret": "secret_m2",
                "bot_traking_id": "trk_bot_m2",
                "app_traking_id": "trk_app_m2",
                "user_name": "Marketer Two Shop",
                "subscription_bot": past,  # Bot expired, app active
                "subscription_app": future,
                "link_bot": "https://t.me/legacy_m2_bot",  # Must be ignored
                "link_app": "https://example.com/m2.apk",
                "link_app_web": "",
                "design_text_offer_ar": "M2 AR {title}",
                "design_text_offer_en": "M2 EN {title}",
            },
        }
        self.design_app: Dict[str, Dict[str, Any]] = {
            "00000": {"modirateur_id": "00000", "sharing_ar": "Default AR", "sharing_en": "Default EN", "telegram_link": "https://t.me/def", "facebook_link": "", "instagram_link": "", "bot_link": "https://t.me/default_bot"},
            "m1": {"modirateur_id": "m1", "sharing_ar": "M1 Share AR", "sharing_en": "M1 Share EN", "telegram_link": "https://t.me/m1", "facebook_link": "https://fb.com/m1", "instagram_link": "", "bot_link": "https://t.me/m1_bot"},
            "m2": {"modirateur_id": "m2", "sharing_ar": "M2 Share AR", "sharing_en": "M2 Share EN", "telegram_link": "https://t.me/m2", "facebook_link": "", "instagram_link": "", "bot_link": ""},
        }
        self.design_bot: Dict[tuple[str, str], Dict[str, Any]] = {}
        self.coupons: List[Dict[str, Any]] = [
            {"modirateur_id": "00000", "country": "DZ,FR", "code_value": "2/15$", "code_1": "C2A", "code_2": "C2B", "code_3": ""},
            {"modirateur_id": "00000", "country": "DZ,FR", "code_value": "4/25$", "code_1": "OTD1104", "code_2": "SAVE4", "code_3": "DEAL4"},
            {"modirateur_id": "00000", "country": "DZ,FR", "code_value": "6/25$", "code_1": "", "code_2": "", "code_3": ""},  # Value-only higher or equal threshold
            {"modirateur_id": "00000", "country": "DZ,FR", "code_value": "8/60$", "code_1": "OTD1108", "code_2": "SAVE8", "code_3": ""},
            {"modirateur_id": "00000", "country": "DZ,FR", "code_value": "12/80$", "code_1": "", "code_2": "", "code_3": ""},  # Higher threshold WITHOUT codes
        ]
        base_coupons = list(self.coupons)
        self.coupons.extend(
            {**row, "modirateur_id": marketer_id}
            for marketer_id in ("m1", "m2")
            for row in base_coupons
        )
        self.coupon_queries: List[tuple[str, str]] = []
        self.offers: Dict[int, Dict[str, Any]] = {
            101: {
                "id": 101,
                "modirateur_id": "m1",
                "country": "DZ, FR",
                "title": "QCY Gaming Headset Heroad VN200Pro",
                "current_price": "25.62 USD",
                "final_price": "",
                "Seller_coupon": "1.06$",
                "observation": "Ships in 24h",
                "link_offer": "https://www.aliexpress.com/item/100500111222333.html",
                "favorit": 0,
                "position": 20,
            },
            102: {
                "id": 102,
                "modirateur_id": "m1",
                "country": "US",
                "title": "US Only Deal",
                "current_price": "40.00 USD",
                "final_price": "35.00 USD",
                "Seller_coupon": "",
                "observation": "",
                "link_offer": "https://www.aliexpress.com/item/100500999888777.html",
                "favorit": 0,
                "position": 5,
            },
        }
        self.app_offer_favorites: set[tuple[str, str, int]] = set()
        self.users_bot: Dict[tuple[str, str], Dict[str, Any]] = {}
        self.users_app: Dict[tuple[str, str], Dict[str, Any]] = {}
        self.admin_update_settings: Optional[Dict[str, Any]] = {
            "version": "",
            "text_version_ar": "",
            "text_version_en": "",
        }

    async def get_marketer(self, modirateur_id: str):
        return self.marketers.get(modirateur_id)

    async def get_admin_app_update_settings(self):
        return self.admin_update_settings

    async def get_marketer_by_utilisateur(self, utilisateur: str):
        alias = (utilisateur or "").strip().casefold()
        return next(
            (
                marketer
                for marketer in self.marketers.values()
                if (marketer.get("utilisateur") or "").strip().casefold() == alias
            ),
            None,
        )

    async def list_marketers(self):
        return list(self.marketers.values())

    async def get_design_bot(self, modirateur_id: str, language: str):
        return self.design_bot.get((modirateur_id, language))

    async def ensure_marketer_bot_defaults(
        self,
        modirateur_id: str,
        *,
        offer_template_ar: str,
        offer_template_en: str,
        design_bot_defaults: Dict[str, Dict[str, str]],
        replace_matching_design_bot_defaults=None,
    ):
        marketer = self.marketers.setdefault(modirateur_id, {"modirateur_id": modirateur_id})
        for key, value in (
            ("design_text_offer_ar", offer_template_ar),
            ("design_text_offer_en", offer_template_en),
        ):
            if not (marketer.get(key) or "").strip():
                marketer[key] = value

        for language, defaults in design_bot_defaults.items():
            design_bot = self.design_bot.setdefault(
                (modirateur_id, language),
                {"modirateur_id": modirateur_id, "language": language},
            )
            for key, value in defaults.items():
                if not (design_bot.get(key) or "").strip():
                    design_bot[key] = value
            for key, previous_value in (
                (replace_matching_design_bot_defaults or {}).get(language, {}).items()
            ):
                if design_bot.get(key) == previous_value:
                    design_bot[key] = defaults[key]

    async def get_design_app(self, modirateur_id: str):
        return self.design_app.get(modirateur_id)

    async def list_coupons_for_marketer_and_country(self, modirateur_id: str, country: str):
        country_code = (country or "").strip().upper()
        marketer_id = (modirateur_id or "").strip()
        self.coupon_queries.append((marketer_id, country_code))
        return [
            row for row in self.coupons
            if row.get("modirateur_id") == marketer_id
            and matches_country_list(row.get("country"), country_code)
        ]

    async def list_coupons_for_marketer(self, modirateur_id: str, country: str):
        rows = await self.list_coupons_for_marketer_and_country(modirateur_id, country)
        return [
            row
            for row in rows
            if any((row.get(f"code_{index}") or "").strip() for index in range(1, 4))
        ]

    async def list_offers_for_marketer(
        self,
        modirateur_id: str,
        country: Optional[str] = None,
        *,
        order_by_position: bool = False,
    ):
        rows = [o for o in self.offers.values() if o["modirateur_id"] == modirateur_id]
        if country:
            rows = [o for o in rows if matches_country_list(o.get("country"), country)]
        if order_by_position:
            rows.sort(
                key=lambda offer: (
                    offer.get("position") is None,
                    -(offer.get("position") if offer.get("position") is not None else 0),
                    offer["id"],
                )
            )
        else:
            rows.sort(key=lambda offer: offer["id"], reverse=True)
        return rows

    async def list_offer_ids_for_marketer(self, modirateur_id: str, country: str):
        rows = [
            row
            for row in self.offers.values()
            if row["modirateur_id"] == modirateur_id
            and matches_country_list(row.get("country"), country)
        ]
        rows.sort(
            key=lambda offer: (
                offer.get("position") is None,
                -(offer.get("position") if offer.get("position") is not None else 0),
                offer["id"],
            )
        )
        return [row["id"] for row in rows]

    async def get_offer_by_id(self, offer_id: int, modirateur_id: Optional[str] = None):
        row = self.offers.get(offer_id)
        if row and modirateur_id and row["modirateur_id"] != modirateur_id:
            return None
        return row

    async def set_app_offer_favorite(
        self, *, offer_id: int, modirateur_id: str, android_id: str, is_favorite: bool
    ):
        offer = self.offers.get(offer_id)
        if not offer or offer["modirateur_id"] != modirateur_id:
            return None
        key = (modirateur_id, android_id, offer_id)
        current = key in self.app_offer_favorites
        changed = current != is_favorite
        if is_favorite and changed:
            self.app_offer_favorites.add(key)
            offer["favorit"] += 1
        elif not is_favorite and changed:
            self.app_offer_favorites.remove(key)
            offer["favorit"] = max(0, offer["favorit"] - 1)
        return {
            "is_favorite": is_favorite,
            "changed": changed,
            "favorit": offer["favorit"],
        }

    async def get_bot_user(self, modirateur_id: str, user_id: str):
        return self.users_bot.get((modirateur_id, str(user_id)))

    async def upsert_bot_user(self, modirateur_id: str, user_id: str, user_name: str, language: str, country: str):
        key = (modirateur_id, str(user_id))
        existing = self.users_bot.get(key)
        if existing:
            existing.update({"user_name": user_name, "language": language, "country": country})
            return existing
        rec = {
            "modirateur_id": modirateur_id,
            "user_id": str(user_id),
            "user_name": user_name,
            "language": language,
            "country": country,
            "request_today": 0,
            "request_lastday": 0,
            "request_thismonth": 0,
            "requests_lastmonth": 0,
            "created_at": datetime.now(ALGIERS_TZ),
        }
        self.users_bot[key] = rec
        return rec

    async def append_marketer_api_error(self, modirateur_id: str, error_message: str):
        marketer = self.marketers.setdefault(modirateur_id, {"modirateur_id": modirateur_id})
        lines = str(marketer.get("messages_error") or "").splitlines()
        lines.append(error_message)
        unique_lines = []
        seen = set()
        for line in lines:
            clean_line = line.strip()
            key = " ".join(clean_line.split()).casefold()
            if clean_line and key not in seen:
                seen.add(key)
                unique_lines.append(clean_line)
        marketer["messages_error"] = "\n".join(unique_lines) or None
        return marketer["messages_error"]

    async def clear_marketer_tracking_id_errors(self, modirateur_id: str):
        marketer = self.marketers.setdefault(modirateur_id, {"modirateur_id": modirateur_id})
        marketer["messages_error"] = "\n".join(
            line for line in str(marketer.get("messages_error") or "").splitlines()
            if "trackingid input parameter error" not in line.casefold()
        ) or None
        return marketer["messages_error"]

    async def increment_bot_user_requests(self, modirateur_id: str, user_id: str, user_name="", language="ar", country="DZ"):
        key = (modirateur_id, str(user_id))
        rec = self.users_bot.get(key)
        if not rec:
            rec = await self.upsert_bot_user(modirateur_id, user_id, user_name, language, country)
        rec["request_today"] += 1
        rec["request_thismonth"] += 1
        return rec

    async def upsert_app_user(self, modirateur_id: str, android_id: str, user_name: str, language: str, country: str):
        key = (modirateur_id, android_id)
        for row in self.users_app.values():
            if row["android_id"] == android_id:
                row.update({
                    "user_name": user_name,
                    "language": language,
                    "country": country,
                })
        existing = self.users_app.get(key)
        if existing:
            existing.update({
                "user_name": user_name,
                "language": language,
                "country": country,
            })
            return existing
        rec = {
            "modirateur_id": modirateur_id,
            "android_id": android_id,
            "user_id": self._new_app_user_id(),
            "user_name": user_name,
            "language": language,
            "country": country,
            "request_today": 0,
            "request_lastday": 0,
            "request_thismonth": 0,
            "requests_lastmonth": 0,
            "created_at": datetime.now(ALGIERS_TZ),
        }
        self.users_app[key] = rec
        return rec

    def _new_app_user_id(self) -> str:
        existing_ids = {str(row.get("user_id")) for row in self.users_app.values()}
        while True:
            candidate = _random_ten_digit_app_user_id()
            if candidate not in existing_ids:
                return candidate

    async def restore_app_user_profile(self, modirateur_id: str, android_id: str):
        key = (modirateur_id, android_id)
        existing = self.users_app.get(key)
        if existing:
            return existing
        source = next(
            (row for row in self.users_app.values() if row["android_id"] == android_id),
            None,
        )
        if not source:
            return None
        key = (modirateur_id, android_id)
        restored = {
            "modirateur_id": modirateur_id,
            "android_id": android_id,
            "user_id": source["user_id"],
            "user_name": source["user_name"],
            "language": source["language"],
            "country": source["country"],
            "request_today": 0,
            "request_lastday": 0,
            "request_thismonth": 0,
            "requests_lastmonth": 0,
            "created_at": datetime.now(ALGIERS_TZ),
        }
        self.users_app[key] = restored
        return restored

    async def increment_app_user_requests(self, modirateur_id: str, android_id: str, user_name="", language="ar", country="DZ"):
        key = (modirateur_id, android_id)
        existing = self.users_app.get(key)
        if not existing:
            existing = await self.upsert_app_user(modirateur_id, android_id, user_name, language, country)
        existing["request_today"] += 1
        existing["request_thismonth"] += 1
        return existing

    async def rollover_daily_counters(self):
        for rec in list(self.users_bot.values()) + list(self.users_app.values()):
            rec["request_lastday"] = rec["request_today"]
            rec["request_today"] = 0
        return {"users_bot_updated": len(self.users_bot), "users_app_updated": len(self.users_app)}

    async def rollover_monthly_counters(self):
        for rec in list(self.users_bot.values()) + list(self.users_app.values()):
            rec["requests_lastmonth"] = rec["request_thismonth"]
            rec["request_thismonth"] = 0
        return {"users_bot_updated": len(self.users_bot), "users_app_updated": len(self.users_app)}


class FakeAliExpressApi(AliExpressApiClient):
    def __init__(self, fail_api: bool = False) -> None:
        self.fail_api = fail_api
        self.detail_calls: List[Dict[str, Any]] = []
        self.shipping_calls: List[Dict[str, Any]] = []
        self.link_calls: List[Dict[str, Any]] = []

    async def get_product_details(
        self, product_id, app_key, app_secret, tracking_id, country="DZ",
        currency="USD", *, fields=None, on_api_error=None, on_tracking_success=None
    ):
        self.detail_calls.append({
            "product_id": product_id,
            "country": country,
            "currency": currency,
            "tracking_id": tracking_id,
            "fields": list(fields) if fields is not None else None,
        })
        if self.fail_api:
            return None
        price_by_country = {
            "DZ": "25.62 USD",
            "FR": "28.50 EUR",
            "ES": "28.50 EUR",
            "BR": "25.62 BRL",
            "SA": "25.62 SAR",
            "US": "24.00 USD",
        }
        return {
            "product_id": str(product_id),
            "title": "QCY Gaming Headset Heroad VN200Pro",
            "image_url": "https://ae01.alicdn.com/kf/sample.jpg",
            "price": price_by_country.get(country or "DZ", "25.62 USD"),
            "original_price": "60.00 USD",
            "discount": "57.3%",
            "store_name": "QCY Gaming Store",
            "evaluate_rate": "86.7%",
            "shop_url": "https://m.aliexpress.com/store/12345?shopId=12345",
            "category_name": "Consumer Electronics",
            "second_category_name": "Headphones",
            "commission_rate": "7%",
            "orders": "6",
            "_shipping_params": {
                "sku_id": f"sku-{product_id}",
                "target_sale_price": price_by_country.get(country or "DZ", "25.62 USD").split()[0],
                "tax_rate": "0.00",
            },
        }

    async def get_product_shipping_fee(
        self,
        *,
        product_id,
        sku_id,
        target_sale_price,
        tax_rate,
        app_key,
        app_secret,
        tracking_id,
        country,
        currency,
        on_api_error=None,
        on_tracking_success=None,
    ):
        call = {
            "product_id": product_id,
            "sku_id": sku_id,
            "target_sale_price": target_sale_price,
            "tax_rate": tax_rate,
            "tracking_id": tracking_id,
            "country": country,
            "currency": currency,
        }
        self.shipping_calls.append(call)
        if self.fail_api:
            return None
        return {"DZ": "3.26", "FR": "2.10"}.get(country, "0")

    async def generate_single_affiliate_link(
        self, source_url, app_key, app_secret, tracking_id,
        *, on_api_error=None, on_tracking_success=None
    ):
        self.link_calls.append({"url": source_url, "tracking_id": tracking_id})
        if self.fail_api:
            return None
        return f"https://s.click.aliexpress.com/e/{tracking_id}?src={hash(source_url) & 0xFFFF}"

    async def generate_eight_offers(
        self, product_id, app_key, app_secret, tracking_id,
        *, offer_keys=None, on_api_error=None, on_tracking_success=None
    ):
        keys = list(offer_keys) if offer_keys is not None else [
            "coin_link",
            "direct_link",
            "super_link",
            "big_save_link",
            "limited_link",
            "potential_link",
            "bundle_direct_link",
            "bundle_page_link",
        ]
        self.link_calls.append({
            "product_id": product_id,
            "tracking_id": tracking_id,
            "batch8": len(keys) == 8,
            "offer_keys": keys,
        })
        return [
            {
                "key": key,
                "name_ar": f"عرض {key}",
                "name_en": key,
                "link": f"https://s.click.aliexpress.com/e/{tracking_id}/{key}/{product_id}",
                "success": True,
            }
            for key in keys
        ]


# ── Tests ─────────────────────────────────────────────────────────────────────


def test_bot_coupons_are_sorted_by_discount_value_and_codes_are_individually_copyable():
    message = format_marketer_coupons(
        [
            {"code_value": "8/60$", "code_1": "EIGHT"},
            {"code_value": "5/34$", "code_1": "FIVE-A", "code_2": "FIVE-B"},
            {"code_value": "2/15$", "code_1": "TWO"},
        ],
        "DZ",
        "ar",
    )

    assert message.index("2/15$") < message.index("5/34$") < message.index("8/60$")
    assert "<code>FIVE-A</code> • <code>FIVE-B</code>" in message


def test_telegram_message_escapes_html_and_wraps_codes_individually():
    message = format_telegram_message_with_copyable_codes(
        "Deal <great> & codes: A&B / SECOND",
        ["A&B", "SECOND"],
    )

    assert message == (
        "Deal &lt;great&gt; &amp; codes: "
        "<code>A&amp;B</code> / <code>SECOND</code>"
    )


def test_coupon_selection_matches_offresupdate_authoritative_logic():
    """Scenario 16: Highest eligible threshold preferring rows with promotional codes."""
    rows = [
        {"code_value": "2/15$", "code_1": "A2", "code_2": "", "code_3": ""},
        {"code_value": "4/25$", "code_1": "OTD1104", "code_2": "SAVE4", "code_3": "DEAL4"},
        {"code_value": "12/80$", "code_1": "", "code_2": "", "code_3": ""},  # Eligible at $85 but NO codes
        {"code_value": "8/60$", "code_1": "OTD1108", "code_2": "SAVE8", "code_3": ""},
    ]
    # At $85, prefers 8/60$ (has codes) over 12/80$ (no codes)
    match = find_best_coupon_with_code_fallback(rows, 85.0)
    assert match is not None
    assert match.value == 8.0
    assert match.threshold == 60.0
    assert match.codes == ["OTD1108", "SAVE8"]

    # When NO eligible row has codes, falls back to highest eligible value-only row
    value_only_rows = [
        {"code_value": "5/20$", "code_1": "", "code_2": "", "code_3": ""},
        {"code_value": "10/50$", "code_1": "", "code_2": "", "code_3": ""},
    ]
    match2 = find_best_coupon_with_code_fallback(value_only_rows, 55.0)
    assert match2 is not None
    assert match2.value == 10.0
    assert match2.codes == []

    # Final price calculation with vs without Seller coupon
    assert calculate_final_price("25.62 USD", find_best_coupon_with_code_fallback(rows, 25.62)) == "21.62 USD"
    assert calculate_final_price("25.62 USD", find_best_coupon_with_code_fallback(rows, 25.62), seller_coupon="1.06$") == "20.56 USD"


def test_shipping_is_added_after_coupon_and_only_for_matching_currency():
    assert add_shipping_fee_to_final_price("21.62 USD", "3.26 USD") == "24.88 USD"
    assert add_shipping_fee_to_final_price("21.62 USD", "3.26 EUR") == "21.62 USD"
    assert add_shipping_fee_to_final_price("21.62 USD", "Free Shipping") == "21.62 USD"
    assert add_shipping_fee_to_final_price("21.62 USD", "N/A") == "21.62 USD"


def test_currency_is_derived_from_country_without_a_database_field():
    assert currency_for_country("DZ") == "USD"
    assert currency_for_country("us") == "USD"
    assert currency_for_country("FR") == "EUR"
    assert currency_for_country("ES") == "EUR"
    assert currency_for_country("BR") == "BRL"
    assert currency_for_country("SA") == "SAR"
    assert currency_for_country(None) == "USD"


@pytest.mark.asyncio
async def test_aliexpress_product_request_uses_country_currency(monkeypatch):
    client = AliExpressApiClient()
    requests: List[Dict[str, Any]] = []

    async def fake_post_signed(method, extra_params, app_key, app_secret, max_retries=3, **kwargs):
        requests.append({"method": method, **extra_params})
        return {
            "aliexpress_affiliate_productdetail_get_response": {
                "resp_result": {
                    "result": {
                        "products": {
                            "product": {
                                "target_sale_price": "12.50",
                                "target_original_price": "25.00",
                                "target_sale_price_currency": "EUR",
                                "target_original_price_currency": "EUR",
                                "product_title": "Sample",
                            "sku_id": "sku-sample",
                            "tax_rate": "0.00",
                            }
                        }
                    }
                }
            }
        }

    monkeypatch.setattr(client, "_post_signed", fake_post_signed)
    try:
        result = await client.get_product_details(
            product_id="100500123",
            app_key="key",
            app_secret="secret",
            tracking_id="tracking",
            country="FR",
            currency=currency_for_country("FR"),
        )
    finally:
        await client.close()

    assert requests[0]["country"] == "FR"
    assert requests[0]["target_currency"] == "EUR"
    assert "sku_id" in requests[0]["fields"]
    assert "tax_rate" in requests[0]["fields"]
    assert result["price"] == "12.50 EUR"
    assert result["original_price"] == "25.00 EUR"
    assert result["_shipping_params"] == {
        "sku_id": "sku-sample",
        "target_sale_price": "12.50",
        "tax_rate": "0.00",
    }

    selective = await client.get_product_details(
        product_id="100500123",
        app_key="key",
        app_secret="secret",
        tracking_id="tracking",
        country="FR",
        currency=currency_for_country("FR"),
        fields=["product_title"],
    )
    assert requests[-1]["fields"] == "product_title"
    assert selective["title"] == "Sample"


@pytest.mark.asyncio
async def test_aliexpress_offer_generation_can_filter_to_requested_keys():
    client = AliExpressApiClient()
    client.generate_single_affiliate_link = AsyncMock(return_value="https://example.com/link")
    try:
        offers = await client.generate_eight_offers(
            product_id="100500123",
            app_key="key",
            app_secret="secret",
            tracking_id="tracking",
            offer_keys=["coin_link"],
        )
    finally:
        await client.close()

    assert [item["key"] for item in offers] == ["coin_link"]
    client.generate_single_affiliate_link.assert_awaited_once()


@pytest.mark.asyncio
async def test_product_details_retries_with_default_but_only_original_success_clears_error():
    requests: List[Dict[str, str]] = []

    async def response_for_request(request):
        params = dict(parse_qsl((await request.aread()).decode()))
        requests.append(params)
        if len(requests) == 1:
            return httpx.Response(
                200,
                json={
                    "aliexpress_affiliate_productdetail_get_response": {
                        "resp_result": {
                            "resp_code": 402,
                            "resp_msg": "TrackingId input parameter error",
                        }
                    }
                },
            )
        return httpx.Response(
            200,
            json={
                "aliexpress_affiliate_productdetail_get_response": {
                    "resp_result": {
                        "resp_code": 200,
                        "result": {
                            "products": {
                                "product": {
                                    "product_title": "Test product",
                                    "target_sale_price": "10.00",
                                    "target_sale_price_currency": "USD",
                                }
                            }
                        }
                    }
                }
            },
        )

    transport = httpx.MockTransport(response_for_request)
    client = AliExpressApiClient(httpx.AsyncClient(transport=transport))
    reported_errors: List[str] = []
    cleared_tracking_errors: List[bool] = []

    async def report_error(message):
        reported_errors.append(message)

    async def clear_tracking_error():
        cleared_tracking_errors.append(True)

    try:
        fallback_result = await client.get_product_details(
            product_id="100500123",
            app_key="marketer-key",
            app_secret="marketer-secret",
            tracking_id="original-bot-id",
            on_api_error=report_error,
            on_tracking_success=clear_tracking_error,
        )
        assert fallback_result["title"] == "Test product"
        assert requests[0]["tracking_id"] == "original-bot-id"
        assert requests[1]["tracking_id"] == "default"
        assert requests[0]["app_key"] == requests[1]["app_key"] == "marketer-key"
        assert requests[0]["product_ids"] == requests[1]["product_ids"] == "100500123"
        assert reported_errors == ["TrackingId input parameter error"]
        assert cleared_tracking_errors == []

        corrected_id_result = await client.get_product_details(
            product_id="100500123",
            app_key="marketer-key",
            app_secret="marketer-secret",
            tracking_id="original-bot-id",
            on_api_error=report_error,
            on_tracking_success=clear_tracking_error,
        )
        assert corrected_id_result["title"] == "Test product"
        assert requests[2]["tracking_id"] == "original-bot-id"
        assert len(reported_errors) == 1
        assert cleared_tracking_errors == [True]
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_affiliate_link_generation_retries_tracking_error_with_default():
    requests: List[Dict[str, str]] = []

    async def response_for_request(request):
        params = dict(parse_qsl((await request.aread()).decode()))
        requests.append(params)
        if len(requests) == 1:
            payload = {
                "aliexpress_affiliate_link_generate_response": {
                    "resp_result": {
                        "resp_code": 402,
                        "resp_msg": "TrackingId input parameter error",
                    }
                }
            }
        else:
            payload = {
                "aliexpress_affiliate_link_generate_response": {
                    "resp_result": {
                        "resp_code": 200,
                        "resp_msg": "Call succeeds",
                        "result": {
                            "promotion_links": {
                                "promotion_link": {
                                    "promotion_link": "https://s.click.aliexpress.com/e/test"
                                }
                            }
                        }
                    }
                }
            }
        return httpx.Response(200, json=payload)

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(response_for_request))
    client = AliExpressApiClient(http_client)
    reported_errors: List[str] = []

    async def report_error(message):
        reported_errors.append(message)

    try:
        link = await client.generate_single_affiliate_link(
            source_url="https://www.aliexpress.com/item/100500123.html",
            app_key="marketer-key",
            app_secret="marketer-secret",
            tracking_id="original-app-id",
            on_api_error=report_error,
        )
        assert link == "https://s.click.aliexpress.com/e/test"
        assert [request["tracking_id"] for request in requests] == [
            "original-app-id",
            "default",
        ]
        assert requests[0]["source_values"] == requests[1]["source_values"]
        assert reported_errors == ["TrackingId input parameter error"]
    finally:
        await http_client.aclose()


@pytest.mark.asyncio
async def test_tracking_error_and_parallel_success_do_not_clear_each_other():
    repo = FakeRepository()
    repo.marketers["m1"]["messages_error"] = "Other API failure"
    service = ProductService(
        repo=repo,
        subscription_resolver=None,
        api_client=None,
        scraper=None,
        cache=PlatformCache(),
    )
    ctx = SimpleNamespace(
        effective_modirateur_id="m1",
        marketer=repo.marketers["m1"],
    )
    collector = ApiErrorCollector()
    on_api_error, on_tracking_success = service._api_callbacks(ctx, collector)

    await on_api_error("TrackingId input parameter error")
    await on_api_error("Another API failure")
    assert repo.marketers["m1"]["messages_error"].splitlines() == [
        "Other API failure",
        "TrackingId input parameter error",
        "Another API failure",
    ]

    await on_tracking_success()
    await service.finalize_tracking_error_state(ctx, collector)
    assert repo.marketers["m1"]["messages_error"].splitlines() == [
        "Other API failure",
        "TrackingId input parameter error",
        "Another API failure",
    ]


@pytest.mark.asyncio
async def test_tracking_error_clears_after_later_request_with_original_success():
    repo = FakeRepository()
    repo.marketers["m1"]["messages_error"] = (
        "Other API failure\nTrackingId input parameter error"
    )
    service = ProductService(
        repo=repo,
        subscription_resolver=None,
        api_client=None,
        scraper=None,
        cache=PlatformCache(),
    )
    ctx = SimpleNamespace(
        effective_modirateur_id="m1",
        marketer=repo.marketers["m1"],
    )
    collector = ApiErrorCollector()
    _, on_tracking_success = service._api_callbacks(ctx, collector)

    await on_tracking_success()
    await service.finalize_tracking_error_state(ctx, collector)

    assert repo.marketers["m1"]["messages_error"].splitlines() == [
        "Other API failure",
    ]


@pytest.mark.asyncio
async def test_existing_rate_limit_error_does_not_block_tracking_error_recording():
    repo = FakeRepository()
    repo.marketers["m1"]["messages_error"] = (
        "Api access frequency exceeds the limit. this ban will last 1 seconds"
    )
    service = ProductService(
        repo=repo,
        subscription_resolver=None,
        api_client=None,
        scraper=None,
        cache=PlatformCache(),
    )
    ctx = SimpleNamespace(
        effective_modirateur_id="m1",
        marketer=repo.marketers["m1"],
    )
    collector = ApiErrorCollector()
    on_api_error, _ = service._api_callbacks(ctx, collector)

    await on_api_error("TrackingId input parameter error")

    assert repo.marketers["m1"]["messages_error"].splitlines() == [
        "Api access frequency exceeds the limit. this ban will last 1 seconds",
        "TrackingId input parameter error",
    ]


@pytest.mark.asyncio
async def test_tracking_error_is_not_cleared_when_request_has_no_original_success():
    repo = FakeRepository()
    repo.marketers["m1"]["messages_error"] = "TrackingId input parameter error"
    service = ProductService(
        repo=repo,
        subscription_resolver=None,
        api_client=None,
        scraper=None,
        cache=PlatformCache(),
    )
    ctx = SimpleNamespace(
        effective_modirateur_id="m1",
        marketer=repo.marketers["m1"],
    )
    collector = ApiErrorCollector()
    await service.finalize_tracking_error_state(ctx, collector)

    assert repo.marketers["m1"]["messages_error"] == "TrackingId input parameter error"


@pytest.mark.asyncio
async def test_api_errors_are_deduplicated_across_product_requests():
    repo = FakeRepository()
    service = ProductService(
        repo=repo,
        subscription_resolver=None,
        api_client=None,
        scraper=None,
        cache=PlatformCache(),
    )
    ctx = SimpleNamespace(
        effective_modirateur_id="m1",
        marketer=repo.marketers["m1"],
    )
    collector = ApiErrorCollector()
    on_api_error_a, _ = service._api_callbacks(ctx, collector)
    on_api_error_b, _ = service._api_callbacks(ctx, collector)

    await asyncio.gather(
        on_api_error_a("TrackingId input parameter error"),
        on_api_error_b(" trackingid INPUT parameter error "),
        on_api_error_a(
            "Api access frequency exceeds the limit. this ban will last 1 seconds"
        ),
        on_api_error_b(
            "API access frequency exceeds the limit. this ban will last 2 seconds"
        ),
        on_api_error_b("A different AliExpress error"),
    )
    assert repo.marketers["m1"]["messages_error"].splitlines() == [
        "TrackingId input parameter error",
        "Api access frequency exceeds the limit. this ban will last 1 seconds",
        "A different AliExpress error",
    ]

    next_request_collector = ApiErrorCollector()
    next_request_error, _ = service._api_callbacks(ctx, next_request_collector)
    await next_request_error("TrackingId input parameter error")
    assert repo.marketers["m1"]["messages_error"].splitlines().count(
        "TrackingId input parameter error"
    ) == 1


@pytest.mark.asyncio
async def test_appending_api_error_collapses_existing_duplicate_lines():
    repo = FakeRepository()
    repo.marketers["m1"]["messages_error"] = (
        "TrackingId input parameter error\n"
        " trackingid   INPUT parameter error \n"
        "Another API failure"
    )

    updated = await repo.append_marketer_api_error(
        "m1",
        "TrackingId input parameter error",
    )

    assert updated.splitlines() == [
        "TrackingId input parameter error",
        "Another API failure",
    ]


def test_shipping_fee_formatting_does_not_claim_free_shipping_when_missing():
    assert _format_shipping_fee(None, "USD") == "N/A"
    assert _format_shipping_fee("0.00", "USD") == "Free Shipping"
    assert _format_shipping_fee("3.26", "USD") == "3.26 USD"
    assert _format_shipping_fee("-1", "USD") == "N/A"


@pytest.mark.asyncio
async def test_aliexpress_shipping_request_only_asks_for_shipping_fee(monkeypatch):
    client = AliExpressApiClient()
    requests: List[Dict[str, Any]] = []

    async def fake_post_signed(method, extra_params, app_key, app_secret, max_retries=3, **kwargs):
        requests.append({"method": method, **extra_params})
        return {
            "aliexpress_affiliate_product_shipping_get_response": {
                "resp_result": {
                    "result": {
                        "shipping_fee": "3.26",
                        "delivery_days": "40",
                    }
                }
            }
        }

    monkeypatch.setattr(client, "_post_signed", fake_post_signed)
    try:
        fee = await client.get_product_shipping_fee(
            product_id="1005005092526543",
            sku_id="12000031628202214",
            target_sale_price="11.80",
            tax_rate="0.00",
            app_key="key",
            app_secret="secret",
            tracking_id="tracking",
            country="dz",
            currency="USD",
        )
    finally:
        await client.close()

    request = requests[0]
    assert request["method"] == "aliexpress.affiliate.product.shipping.get"
    assert request["fields"] == "shipping_fee"
    assert "country" not in request
    assert request["ship_to_country"] == "DZ"
    assert request["target_sale_price"] == "11.80"
    assert request["tax_rate"] == "0.00"
    assert fee == "3.26"


@pytest.mark.asyncio
async def test_independent_subscriptions_and_landing_fallback_and_live_renewal():
    """Scenarios 4, 5, 6, 7: Independent app/bot fallback, Section 6.3 landing rule, live renewal."""
    repo = FakeRepository()
    cipher = CredentialCipher("")
    cache = PlatformCache()
    resolver = SubscriptionResolver(repo, cipher, cache)

    # m2 has bot EXPIRED, app ACTIVE
    ctx_app = await resolver.resolve("m2", interface="app")
    ctx_bot = await resolver.resolve("m2", interface="bot")
    ctx_landing = await resolver.resolve("m2", interface="landing")

    assert ctx_app.effective_modirateur_id == "m2" and not ctx_app.is_fallback
    assert ctx_app.tracking_id == "trk_app_m2"
    ctx_by_alias = await resolver.resolve("RaBaH", interface="app")
    assert ctx_by_alias.original_modirateur_id == "m1"
    assert ctx_by_alias.effective_modirateur_id == "m1"

    assert ctx_bot.effective_modirateur_id == "00000" and ctx_bot.is_fallback
    assert ctx_bot.original_modirateur_id == "m2"
    assert ctx_bot.tracking_id == "trk_bot_00000"

    # Section 6.3: Landing page uses m2 because app subscription is still active!
    assert ctx_landing.effective_modirateur_id == "m2" and not ctx_landing.is_fallback

    # Now expire m2's app subscription too -> BOTH expired -> landing falls back to 00000
    past = (datetime.now(ALGIERS_TZ) - timedelta(days=2)).isoformat()
    repo.marketers["m2"]["subscription_app"] = past
    ctx_app_exp = await resolver.resolve("m2", interface="app")
    ctx_landing_exp = await resolver.resolve("m2", interface="landing")
    assert ctx_app_exp.effective_modirateur_id == "00000" and ctx_app_exp.is_fallback
    assert ctx_landing_exp.effective_modirateur_id == "00000" and ctx_landing_exp.is_fallback

    # Renew bot subscription WITHOUT restarting server -> bot & landing automatically return to m2!
    future = (datetime.now(ALGIERS_TZ) + timedelta(days=30)).isoformat()
    repo.marketers["m2"]["subscription_bot"] = future
    ctx_bot_renewed = await resolver.resolve("m2", interface="bot")
    ctx_landing_renewed = await resolver.resolve("m2", interface="landing")
    assert ctx_bot_renewed.effective_modirateur_id == "m2" and not ctx_bot_renewed.is_fallback
    assert ctx_landing_renewed.effective_modirateur_id == "m2" and not ctx_landing_renewed.is_fallback
    # App is still expired -> stays on 00000
    ctx_app_still_exp = await resolver.resolve("m2", interface="app")
    assert ctx_app_still_exp.effective_modirateur_id == "00000"


@pytest.mark.asyncio
async def test_multi_tenant_users_bot_and_app_identity_and_counters():
    """App users keep separate marketer rows while restoring the same device profile."""
    repo = FakeRepository()

    # One Telegram user (999) uses TWO different marketer bots independently
    await repo.upsert_bot_user("m1", "999", "Ali", "ar", "DZ")
    await repo.upsert_bot_user("m2", "999", "Ali", "en", "FR")
    await repo.increment_bot_user_requests("m1", "999")
    await repo.increment_bot_user_requests("m1", "999")
    await repo.increment_bot_user_requests("m2", "999")

    u_m1 = await repo.get_bot_user("m1", "999")
    u_m2 = await repo.get_bot_user("m2", "999")
    assert u_m1["language"] == "ar" and u_m1["country"] == "DZ" and u_m1["request_today"] == 2
    assert u_m2["language"] == "en" and u_m2["country"] == "FR" and u_m2["request_today"] == 1

    # Another marketer app gets a separate row with the existing device profile.
    await repo.upsert_app_user("m1", "dev_abc", "Sara", "ar", "DZ")
    await repo.increment_app_user_requests("m1", "dev_abc")
    restored = await repo.restore_app_user_profile("m2", "dev_abc")
    assert restored["user_name"] == "Sara"
    assert restored["language"] == "ar"
    assert restored["country"] == "DZ"
    assert len(repo.users_app) == 2
    assert repo.users_app[("m1", "dev_abc")]["modirateur_id"] == "m1"
    assert repo.users_app[("m1", "dev_abc")]["request_today"] == 1
    assert repo.users_app[("m2", "dev_abc")]["modirateur_id"] == "m2"
    assert repo.users_app[("m2", "dev_abc")]["request_today"] == 0
    await repo.increment_app_user_requests("m2", "dev_abc")

    # Profile changes stay in sync; request counters remain marketer-specific.
    await repo.upsert_app_user("m2", "dev_abc", "Sara", "en", "ES")
    assert repo.users_app[("m1", "dev_abc")]["country"] == "ES"
    assert repo.users_app[("m2", "dev_abc")]["country"] == "ES"
    assert repo.users_app[("m1", "dev_abc")]["request_today"] == 1
    assert repo.users_app[("m2", "dev_abc")]["request_today"] == 1

    # Daily & Monthly counter rollover (idempotent in-process)
    scheduler = CounterRolloverScheduler(repo)
    now = datetime(2026, 12, 14, 0, 0, tzinfo=ALGIERS_TZ)
    res1 = await scheduler.run_daily_rollover(now=now)
    res2 = await scheduler.run_daily_rollover(now=now)  # Duplicate on same day skipped
    assert res1 is not None and res2 is None
    assert repo.users_bot[("m1", "999")]["request_lastday"] == 2
    assert repo.users_bot[("m1", "999")]["request_today"] == 0
    assert repo.users_app[("m1", "dev_abc")]["request_lastday"] == 1
    assert repo.users_app[("m1", "dev_abc")]["request_today"] == 0
    assert repo.users_app[("m2", "dev_abc")]["request_lastday"] == 1
    assert repo.users_app[("m2", "dev_abc")]["request_today"] == 0

    mres1 = await scheduler.run_monthly_rollover(now=now)
    mres2 = await scheduler.run_monthly_rollover(now=now)
    assert mres1 is not None and mres2 is None
    assert repo.users_bot[("m1", "999")]["requests_lastmonth"] == 2
    assert repo.users_bot[("m1", "999")]["request_thismonth"] == 0


@pytest.mark.asyncio
async def test_shared_product_cache_country_prices_and_affiliate_isolation():
    """Scenarios 11, 12, 13, 14, 15, 17: Multi-country, multi-marketer, bot vs app, invalidation."""
    repo = FakeRepository()
    cipher = CredentialCipher("")
    cache = PlatformCache()
    resolver = SubscriptionResolver(repo, cipher, cache)
    api = FakeAliExpressApi()
    scraper = ExternalScraperService(Settings(bot_scrape_url="", scrape_api_key=""), cache)
    svc = ProductService(repo, resolver, api, scraper, cache)

    url = "https://www.aliexpress.com/item/100500111222333.html"

    # 1. Marketer m1 via APP in DZ
    r_m1_app_dz = await svc.process_product_url(
        raw_url=url, modirateur_id="m1", interface="app", user_identity="dev1", country="DZ"
    )
    assert r_m1_app_dz["price"] == "25.62 USD"
    assert api.detail_calls[-1]["currency"] == "USD"
    assert "trk_app_m1" in r_m1_app_dz["offers"][0]["link"]
    assert r_m1_app_dz["category_name"] == "Consumer Electronics"
    assert r_m1_app_dz["first_level_category_name"] == "Headphones"
    assert r_m1_app_dz["shipping_fees"] == "3.26 USD"
    assert "seller_coupon" not in r_m1_app_dz  # Seller coupon NEVER on normal product details!

    # 2. Same product from FR -> preserves DZ price & global product, fetches only FR price
    r_m1_app_fr = await svc.process_product_url(
        raw_url=url, modirateur_id="m1", interface="app", user_identity="dev1", country="FR"
    )
    assert r_m1_app_fr["price"] == "28.50 EUR"
    assert r_m1_app_fr["final_price"] == "26.60 EUR"
    assert r_m1_app_fr["coupon_value"] == "4 $"
    assert api.detail_calls[-1]["currency"] == "EUR"
    assert r_m1_app_fr["shipping_fees"] == "2.10 EUR"
    assert cache.get_country_price("100500111222333", "DZ")["price"] == "25.62 USD"
    assert cache.get_country_price("100500111222333", "FR")["price"] == "28.50 EUR"
    assert cache.get_shipping_fee("100500111222333", "sku-100500111222333", "DZ", "USD") == "3.26 USD"
    assert cache.get_shipping_fee("100500111222333", "sku-100500111222333", "FR", "EUR") == "2.10 EUR"

    # 3. Same product from m1 via BOT in DZ -> reuses global+DZ cache (0 new detail API calls!), uses bot_traking_id
    detail_calls_before = len(api.detail_calls)
    shipping_calls_before = len(api.shipping_calls)
    r_m1_bot_dz = await svc.process_product_url(
        raw_url=url, modirateur_id="m1", interface="bot", user_identity="tg1", country="DZ"
    )
    assert len(api.detail_calls) == detail_calls_before  # Cache hit!
    assert len(api.shipping_calls) == shipping_calls_before  # Country/SKU shipping cache hit!
    assert "trk_bot_m1" in r_m1_bot_dz["offers"][0]["link"]
    assert r_m1_bot_dz["price"] == "25.62 USD"

    # Bot responses use the same country-specific currency as the app.
    r_m1_bot_fr = await svc.process_product_url(
        raw_url=url, modirateur_id="m1", interface="bot", user_identity="tg1", country="FR"
    )
    assert r_m1_bot_fr["price"] == "28.50 EUR"
    assert r_m1_bot_fr["final_price"] == "26.60 EUR"

    # 4. Same product from m2 via APP in DZ -> reuses global+DZ cache, uses m2's app_traking_id
    r_m2_app_dz = await svc.process_product_url(
        raw_url=url, modirateur_id="m2", interface="app", user_identity="dev2", country="DZ"
    )
    assert len(api.detail_calls) == detail_calls_before
    assert "trk_app_m2" in r_m2_app_dz["offers"][0]["link"]

    # 5. Tracking ID change on m1's app invalidates ONLY m1's app affiliate cache, keeping global cache intact
    repo.marketers["m1"]["app_traking_id"] = "trk_app_m1_NEW"
    r_m1_app_after = await svc.process_product_url(
        raw_url=url, modirateur_id="m1", interface="app", user_identity="dev1", country="DZ"
    )
    assert "trk_app_m1_NEW" in r_m1_app_after["offers"][0]["link"]
    assert cache.get_global_product("100500111222333") is not None


@pytest.mark.asyncio
async def test_bot_product_template_fetches_only_required_fields_offers_and_shipping():
    repo = FakeRepository()
    cache = PlatformCache()
    resolver = SubscriptionResolver(repo, CredentialCipher(""), cache)
    api = FakeAliExpressApi()
    scraper = ExternalScraperService(Settings(bot_scrape_url="", scrape_api_key=""), cache)
    service = ProductService(repo, resolver, api, scraper, cache)
    template = "اسم المنتج: {title}\n{coin_link}"

    requirements = product_template_requirements(
        template,
        include_product_image=True,
    )
    assert requirements.api_fields == frozenset(
        {"product_title", "product_main_image_url"}
    )
    assert requirements.offer_keys == frozenset({"coin_link"})
    assert not requirements.needs_shipping_fee

    result = await service.process_product_url(
        raw_url="https://www.aliexpress.com/item/100500111222333.html",
        modirateur_id="m1",
        interface="bot",
        user_identity="tg-selective",
        message_template=template,
        count_request=False,
    )

    assert set(api.detail_calls[0]["fields"]) == {
        "product_title",
        "product_main_image_url",
    }
    assert api.link_calls[0]["offer_keys"] == ["coin_link"]
    assert not api.shipping_calls
    assert [item["key"] for item in result["offers"]] == ["coin_link"]
    assert set(result["_loaded_api_fields"]) == {
        "product_title",
        "product_main_image_url",
    }

    shipping_result = await service.process_product_url(
        raw_url="https://www.aliexpress.com/item/100500111222333.html",
        modirateur_id="m1",
        interface="bot",
        user_identity="tg-selective",
        message_template="الإجمالي: {finalPrice}",
        count_request=False,
    )
    assert set(api.detail_calls[-1]["fields"]) == {
        "sale_price",
        "app_sale_price",
        "target_sale_price",
        "target_sale_price_currency",
        "sku_id",
        "tax_rate",
    }
    assert len(api.shipping_calls) == 1
    assert shipping_result["shipping_fees"] == "3.26 USD"
    assert shipping_result["final_price"] == "24.88 USD"

    app_result = await service.process_product_url(
        raw_url="https://www.aliexpress.com/item/100500111222333.html",
        modirateur_id="m1",
        interface="app",
        user_identity="app-after-selective-bot",
        count_request=False,
    )
    assert app_result["store_name"] == "QCY Gaming Store"
    assert app_result["price"] == "25.62 USD"
    assert app_result["shipping_fees"] == "3.26 USD"
    assert "shop_name" in api.detail_calls[-1]["fields"]
    assert len(api.shipping_calls) == 1

    store_result = await service.process_product_url(
        raw_url="https://www.aliexpress.com/item/100500111222333.html",
        modirateur_id="m1",
        interface="bot",
        user_identity="tg-selective",
        message_template="المتجر: {shopUrl}",
        count_request=False,
    )
    assert "trk_bot_m1" in store_result["affiliate_store_url"]
    assert "store/12345" in api.link_calls[-1]["url"]

    product_link_result = await service.process_product_url(
        raw_url="https://www.aliexpress.com/item/100500111222333.html",
        modirateur_id="m1",
        interface="bot",
        user_identity="tg-selective",
        message_template="{link_offer}",
        count_request=False,
    )
    assert product_link_result["link_offer"]
    assert api.link_calls[-1]["url"].endswith("100500111222333.html")

    repo.marketers["m1"]["cashback_rate"] = "50%"
    cashback_template = "Cashback: {commission_cashback}"
    cashback_result = await service.process_product_url(
        raw_url="https://www.aliexpress.com/item/100500111222334.html",
        modirateur_id="m1",
        interface="bot",
        user_identity="tg-cashback",
        message_template=cashback_template,
        count_request=False,
    )
    assert cashback_result["commission_cashback"] == "0.90 USD"
    assert set(api.detail_calls[-1]["fields"]) == {
        "sale_price",
        "app_sale_price",
        "target_sale_price",
        "target_sale_price_currency",
        "commission_rate",
        "product_main_image_url",
    }
    assert render_template(
        cashback_template, cashback_result, cashback_template
    ) == "Cashback: 0.90 USD"


@pytest.mark.asyncio
async def test_product_and_offer_coupons_are_scoped_by_marketer_and_country():
    repo = FakeRepository()
    repo.coupons = [
        {"modirateur_id": "m1", "country": "FR", "code_value": "2/15€", "code_1": "FR2", "code_2": "", "code_3": ""},
        {"modirateur_id": "m1", "country": "FR,ES", "code_value": "3/20€", "code_1": "EU3", "code_2": "", "code_3": ""},
        {"modirateur_id": "m1", "country": "DZ", "code_value": "4/25$", "code_1": "DZ4", "code_2": "", "code_3": ""},
        {"modirateur_id": "m1", "country": "", "code_value": "8/20$", "code_1": "GLOBAL8", "code_2": "", "code_3": ""},
        {"modirateur_id": "m2", "country": "FR", "code_value": "9/15€", "code_1": "M2FR", "code_2": "", "code_3": ""},
        {"modirateur_id": "00000", "country": "FR", "code_value": "10/15€", "code_1": "DEFAULTFR", "code_2": "", "code_3": ""},
    ]
    cipher = CredentialCipher("")
    cache = PlatformCache()
    resolver = SubscriptionResolver(repo, cipher, cache)
    api = FakeAliExpressApi()
    scraper = ExternalScraperService(Settings(bot_scrape_url="", scrape_api_key=""), cache)
    product_service = ProductService(repo, resolver, api, scraper, cache)
    offer_service = OfferService(repo, resolver, product_service, cache)
    url = "https://www.aliexpress.com/item/100500111222333.html"

    app_fr = await product_service.process_product_url(
        raw_url=url,
        modirateur_id="m1",
        interface="app",
        user_identity="dev-fr",
        country="FR",
    )
    assert app_fr["promo_codes"] == ["EU3"]
    assert app_fr["coupon_value"] == "3 €"
    assert app_fr["final_price"] == "27.60 EUR"

    bot_fr = await product_service.process_product_url(
        raw_url=url,
        modirateur_id="m1",
        interface="bot",
        user_identity="tg-fr",
        country="FR",
    )
    assert bot_fr["promo_codes"] == ["EU3"]

    # Another marketer's coupon and the default marketer's coupon must not leak into m1's result.
    m2_fr = await product_service.process_product_url(
        raw_url=url,
        modirateur_id="m2",
        interface="app",
        user_identity="dev-m2-fr",
        country="FR",
    )
    assert m2_fr["promo_codes"] == ["M2FR"]

    app_dz = await product_service.process_product_url(
        raw_url=url,
        modirateur_id="m1",
        interface="app",
        user_identity="dev-dz",
        country="DZ",
    )
    assert app_dz["promo_codes"] == ["DZ4"]
    assert app_dz["final_price"] == "24.88 USD"

    app_us = await product_service.process_product_url(
        raw_url=url,
        modirateur_id="m1",
        interface="app",
        user_identity="dev-us",
        country="US",
    )
    assert app_us["promo_codes"] == []
    assert app_us["coupon_value"] == ""

    offer_fr = await offer_service.get_offer_details_by_id(
        offer_id=101,
        modirateur_id="m1",
        interface="app",
        user_identity="dev-fr",
        country="FR",
    )
    assert offer_fr["promo_codes"] == ["EU3"]
    assert "GLOBAL8" not in offer_fr["promo_codes"]
    assert "DEFAULTFR" not in offer_fr["promo_codes"]

    bot_offer_fr = await offer_service.get_offer_details_by_id(
        offer_id=101,
        modirateur_id="m1",
        interface="bot",
        user_identity="tg-fr",
        country="FR",
    )
    assert bot_offer_fr["promo_codes"] == ["EU3"]
    repo.marketers["m1"]["cashback_rate"] = "50%"
    repo.marketers["m1"]["design_text_offer_ar"] = "{commission_cashback}"
    repo.marketers["m1"]["design_text_offer_en"] = "{commission_cashback}"
    bot_offer_cashback = await offer_service.get_offer_details_by_id(
        offer_id=101,
        modirateur_id="m1",
        interface="bot",
        user_identity="tg-fr-cashback",
        country="FR",
    )
    assert bot_offer_cashback["share_text"] == "0.90 USD"
    assert set(repo.coupon_queries) == {
        ("m1", "FR"),
        ("m1", "DZ"),
        ("m1", "US"),
        ("m2", "FR"),
    }


def test_commission_cashback_formula_and_currency_formatting():
    assert calculate_commission_cashback("100 USD", "10%", "50%") == "5.00 USD"
    assert calculate_commission_cashback("$100.00", "10%", "50%") == "$5.00"
    assert calculate_commission_cashback("N/A", "10%", "50%") == ""


@pytest.mark.asyncio
async def test_shipping_does_not_make_coupon_threshold_eligible_for_app_or_bot():
    repo = FakeRepository()
    repo.coupons = [
        {
            "modirateur_id": "m1",
            "country": "DZ",
            "code_value": "1/27$",
            "code_1": "PRICE-ONLY",
            "code_2": "",
            "code_3": "",
        }
    ]
    cache = PlatformCache()
    resolver = SubscriptionResolver(repo, CredentialCipher(""), cache)
    api = FakeAliExpressApi()
    scraper = ExternalScraperService(Settings(bot_scrape_url="", scrape_api_key=""), cache)
    product_service = ProductService(repo, resolver, api, scraper, cache)
    url = "https://www.aliexpress.com/item/100500111222333.html"

    for interface, user_identity in (("app", "dev-shipping"), ("bot", "tg-shipping")):
        result = await product_service.process_product_url(
            raw_url=url,
            modirateur_id="m1",
            interface=interface,
            user_identity=user_identity,
            country="DZ",
        )
        assert result["price"] == "25.62 USD"
        assert result["shipping_fees"] == "3.26 USD"
        assert result["promo_codes"] == []
        assert result["coupon_value"] == ""
        assert result["final_price"] == "28.88 USD"


@pytest.mark.asyncio
async def test_offer_details_seller_coupon_country_filter_and_deletion():
    """Scenarios 17, 18, 19, 20: Comma-separated country filtering, Seller_coupon, deleted offer 404."""
    repo = FakeRepository()
    cipher = CredentialCipher("")
    cache = PlatformCache()
    resolver = SubscriptionResolver(repo, cipher, cache)
    api = FakeAliExpressApi()
    scraper = ExternalScraperService(Settings(bot_scrape_url="", scrape_api_key=""), cache)
    psvc = ProductService(repo, resolver, api, scraper, cache)
    osvc = OfferService(repo, resolver, psvc, cache)

    # Offer 101 has country "DZ, FR" -> visible in both DZ and FR, not US
    dz_list = await osvc.list_offer_cards(modirateur_id="m1", interface="app", country="DZ")
    fr_list = await osvc.list_offer_cards(modirateur_id="m1", interface="app", country="FR")
    us_list = await osvc.list_offer_cards(modirateur_id="m1", interface="app", country="US")
    assert [o["id"] for o in dz_list["offers"]] == [101]
    assert [o["id"] for o in fr_list["offers"]] == [101]
    assert [o["id"] for o in us_list["offers"]] == [102]
    assert await osvc.list_offer_ids(
        modirateur_id="m1", interface="bot", country="DZ"
    ) == [101]
    assert await osvc.list_offer_ids(
        modirateur_id="m1", interface="bot", country="US"
    ) == [102]

    # App cards and bot pagination use descending marketer position.
    repo.offers[102]["country"] = "DZ"
    repo.offers[101]["position"] = 5
    repo.offers[102]["position"] = 20
    app_position_order = await osvc.list_offer_cards(
        modirateur_id="m1", interface="app", country="DZ"
    )
    assert [offer["id"] for offer in app_position_order["offers"]] == [102, 101]
    assert await osvc.list_offer_ids(
        modirateur_id="m1", interface="bot", country="DZ"
    ) == [102, 101]

    # Discounts reduce the product price; the shipping fee is added afterward.
    details = await osvc.get_offer_details_by_id(
        offer_id=101, modirateur_id="m1", interface="app", user_identity="dev1", country="DZ", language="ar"
    )
    assert details["seller_coupon"] == "1.06$"
    assert details["final_price"] == "23.82 USD"
    assert "OTD1104" in details["promo_codes"]
    assert "trk_app_m1" in details["buy_now_url"]
    assert "M1 AR" in details["share_text_ar"]

    # Delete offer -> returns OfferNotFoundError cleanly
    del repo.offers[101]
    with pytest.raises(OfferNotFoundError):
        await osvc.get_offer_details_by_id(
            offer_id=101, modirateur_id="m1", interface="app", user_identity="dev1", country="DZ"
        )


def test_preloading_offer_does_not_count_until_user_opens_it():
    repo = FakeRepository()
    cipher = CredentialCipher("")
    cache = PlatformCache()
    resolver = SubscriptionResolver(repo, cipher, cache)
    api = FakeAliExpressApi()
    scraper = ExternalScraperService(Settings(bot_scrape_url="", scrape_api_key=""), cache)
    product_service = ProductService(repo, resolver, api, scraper, cache)
    offer_service = OfferService(repo, resolver, product_service, cache)

    app = FastAPI()
    app.state.db_pool = type("ConnectedPool", (), {"is_connected": True})()
    app.state.offer_service = offer_service
    app.include_router(app_api.router)
    client = TestClient(app)

    params = {
        "modirateur_id": "m1",
        "android_id": "dev_preload",
        "country": "DZ",
        "language": "ar",
        "user_name": "Preload Test",
    }
    preloaded = client.post("/api/v1/app/offers/101/preload", json=params)
    assert preloaded.status_code == 200
    assert "dev_preload" not in repo.users_app

    opened = client.get("/api/v1/app/offers/101", params=params)
    assert opened.status_code == 200
    assert repo.users_app[("m1", "dev_preload")]["request_today"] == 1


def test_offer_favorite_counter_is_idempotent_and_marketer_scoped():
    repo = FakeRepository()
    app = FastAPI()
    app.state.db_pool = type("ConnectedPool", (), {"is_connected": True})()
    app.state.repo = repo
    app.include_router(app_api.router)
    client = TestClient(app)
    payload = {
        "modirateur_id": "m1",
        "android_id": "device-1",
        "is_favorite": True,
    }

    first_add = client.post("/api/v1/app/offers/101/favorite", json=payload)
    duplicate_add = client.post("/api/v1/app/offers/101/favorite", json=payload)
    assert first_add.status_code == 200
    assert first_add.json() == {"is_favorite": True, "changed": True, "favorit": 1}
    assert duplicate_add.json() == {"is_favorite": True, "changed": False, "favorit": 1}

    second_install_add = client.post(
        "/api/v1/app/offers/101/favorite",
        json={**payload, "android_id": "device-2"},
    )
    assert second_install_add.json() == {
        "is_favorite": True,
        "changed": True,
        "favorit": 2,
    }

    payload["is_favorite"] = False
    first_remove = client.post("/api/v1/app/offers/101/favorite", json=payload)
    duplicate_remove = client.post("/api/v1/app/offers/101/favorite", json=payload)
    assert first_remove.json() == {"is_favorite": False, "changed": True, "favorit": 1}
    assert duplicate_remove.json() == {"is_favorite": False, "changed": False, "favorit": 1}

    second_install_remove = client.post(
        "/api/v1/app/offers/101/favorite",
        json={"modirateur_id": "m1", "android_id": "device-2", "is_favorite": False},
    )
    assert second_install_remove.json() == {
        "is_favorite": False,
        "changed": True,
        "favorit": 0,
    }

    wrong_marketer = client.post(
        "/api/v1/app/offers/101/favorite",
        json={**payload, "modirateur_id": "m2", "is_favorite": True},
    )
    assert wrong_marketer.status_code == 404
    assert repo.offers[101]["favorit"] == 0


def test_app_update_info_uses_admin_version_text_and_current_marketer_link():
    repo = FakeRepository()
    repo.admin_update_settings = {
        "version": "1.0.1",
        "text_version_ar": "يلزم تحديث التطبيق",
        "text_version_en": "An app update is required",
    }
    repo.marketers["00000"].update(
        {
            "version": "9.9.9",
            "text_version_ar": "Legacy marketer message",
            "text_version_en": "Legacy marketer message",
            "link_page": "https://updates.example.com/default",
        }
    )
    repo.marketers["m1"]["link_page"] = "https://updates.example.com/m1"

    app = FastAPI()
    app.state.db_pool = type("ConnectedPool", (), {"is_connected": True})()
    app.state.repo = repo
    app.include_router(app_api.router)
    client = TestClient(app)

    response = client.get("/api/v1/app/update-info/m1")

    assert response.status_code == 200
    assert response.json() == {
        "version": "1.0.1",
        "text_version_ar": "يلزم تحديث التطبيق",
        "text_version_en": "An app update is required",
        "link_page": "https://updates.example.com/m1",
    }


def test_app_update_info_accepts_marketer_alias_and_rejects_unknown_marketer():
    repo = FakeRepository()
    app = FastAPI()
    app.state.db_pool = type("ConnectedPool", (), {"is_connected": True})()
    app.state.repo = repo
    app.include_router(app_api.router)
    client = TestClient(app)

    assert client.get("/api/v1/app/update-info/rabah").status_code == 200
    assert client.get("/api/v1/app/update-info/unknown").status_code == 404


@pytest.mark.asyncio
async def test_multi_bot_manager_new_marketer_token_change_and_invalid_token_isolation():
    """Scenarios 8, 9, 10: New marketer detection, token rotation, invalid token isolation."""
    repo = FakeRepository()
    cipher = CredentialCipher("")
    cache = PlatformCache()
    resolver = SubscriptionResolver(repo, cipher, cache)
    api = FakeAliExpressApi()
    scraper = ExternalScraperService(Settings(bot_scrape_url="", scrape_api_key=""), cache)
    psvc = ProductService(repo, resolver, api, scraper, cache)
    osvc = OfferService(repo, resolver, psvc, cache)

    mgr = MultiBotManager(
        repo=repo, cipher=cipher, resolver=resolver,
        product_service=psvc, offer_service=osvc, cache=cache,
    )

    started_tokens: List[tuple[str, str]] = []
    stopped_ids: List[str] = []

    async def fake_start(mid: str, token: str) -> bool:
        if "INVALID" in token:
            mgr._failed_tokens[mid] = token
            return False
        mgr._running[mid] = type("Inst", (), {"modirateur_id": mid, "token": token})()
        started_tokens.append((mid, token))
        return True

    async def fake_stop(mid: str) -> None:
        mgr._running.pop(mid, None)
        stopped_ids.append(mid)

    mgr._start_bot = fake_start  # type: ignore[method-assign]
    mgr._stop_bot = fake_stop  # type: ignore[method-assign]

    # Initial sync starts 00000, m1, m2 (m2 runs even though subscription_bot expired!)
    s1 = await mgr.sync_bots_once()
    assert s1["started"] == 3
    assert set(mgr.running_bot_ids) == {"00000", "m1", "m2"}

    # Insert new marketer m3 with valid token AND m4 with INVALID token
    repo.marketers["m3"] = {**repo.marketers["m1"], "modirateur_id": "m3", "telegram_teken": "token_m3_new"}
    repo.marketers["m4"] = {**repo.marketers["m1"], "modirateur_id": "m4", "telegram_teken": "INVALID_TOKEN"}

    # Rotate m1's token
    repo.marketers["m1"]["telegram_teken"] = "token_m1_rotated"

    s2 = await mgr.sync_bots_once()
    assert s2["started"] == 1  # m3
    assert s2["restarted"] == 1  # m1
    assert s2["failed"] == 1  # m4 isolated!
    assert s2["unchanged"] == 2  # 00000 and m2 were NOT restarted!
    assert "m1" in stopped_ids
    assert "00000" not in stopped_ids
    assert "m2" not in stopped_ids
    assert set(mgr.running_bot_ids) == {"00000", "m1", "m2", "m3"}


@pytest.mark.asyncio
async def test_api_unavailable_and_scraping_fallback_and_scraping_unavailable():
    """Scenarios 24 & 25: AliExpress API unavailable -> scraping fallback; scraping unavailable -> safe."""
    repo = FakeRepository()
    cipher = CredentialCipher("")
    cache = PlatformCache()
    resolver = SubscriptionResolver(repo, cipher, cache)
    failing_api = FakeAliExpressApi(fail_api=True)

    # Case A: Scraping API succeeds with title & image
    scraper_ok = ExternalScraperService(Settings(bot_scrape_url="https://scraper.test", scrape_api_key="k"), cache)
    scraper_ok.scrape_title_and_image = AsyncMock(
        return_value={"title": "Scraped Title", "image_url": "https://ae01.alicdn.com/scraped.jpg"}
    )
    svc_ok = ProductService(repo, resolver, failing_api, scraper_ok, cache)
    res_ok = await svc_ok.process_product_url(
        raw_url="https://www.aliexpress.com/item/100500555666777.html",
        modirateur_id="m1", interface="app", user_identity="dev1", country="DZ",
    )
    assert res_ok["title"] == "Scraped Title"
    assert res_ok["image_url"] == "https://ae01.alicdn.com/scraped.jpg"

    # Case B: Both AliExpress API and Scraping API unavailable -> returns controlled response, no crash
    cache2 = PlatformCache()
    scraper_down = ExternalScraperService(Settings(bot_scrape_url="", scrape_api_key=""), cache2)
    svc_down = ProductService(repo, resolver, failing_api, scraper_down, cache2)
    res_down = await svc_down.process_product_url(
        raw_url="https://www.aliexpress.com/item/100500555666888.html",
        modirateur_id="m1", interface="app", user_identity="dev1", country="DZ",
    )
    assert res_down["product_id"] == "100500555666888"
    assert res_down["price"] == "N/A"


def test_http_endpoints_degraded_supabase_and_missing_landing_links():
    """Scenarios 22 & 23: Missing app/bot links on landing page + Supabase unavailable 503."""
    # 1. Supabase unavailable -> graceful 503
    app_down = FastAPI()
    app_down.state.db_pool = type("Pool", (), {"is_connected": False})()
    app_down.include_router(health.router)
    app_down.include_router(app_api.router)
    app_down.include_router(landing_api.router)
    client_down = TestClient(app_down)

    assert client_down.get("/api/v1/health").json()["status"] == "degraded"
    assert client_down.get("/api/v1/landing/m1").status_code == 503
    assert client_down.get("/api/v1/app/bootstrap/m1").status_code == 503

    # 2. Live landing page with missing link_app (m1) and missing link_bot (m2)
    repo = FakeRepository()
    cipher = CredentialCipher("")
    cache = PlatformCache()
    resolver = SubscriptionResolver(repo, cipher, cache)
    api = FakeAliExpressApi()
    scraper = ExternalScraperService(Settings(bot_scrape_url="", scrape_api_key=""), cache)
    product_service = ProductService(repo, resolver, api, scraper, cache)
    offer_service = OfferService(repo, resolver, product_service, cache)

    app_up = FastAPI()
    app_up.state.db_pool = type("Pool", (), {"is_connected": True})()
    app_up.state.repo = repo
    app_up.state.subscription_resolver = resolver
    app_up.state.cache = cache
    app_up.state.offer_service = offer_service
    app_up.include_router(landing_api.router)
    app_up.include_router(app_api.router)
    client_up = TestClient(app_up)

    r_m1 = client_up.get("/api/v1/landing/m1").json()
    assert r_m1["has_app_link"] is False
    assert r_m1["has_app_web_link"] is True
    assert r_m1["link_app_web"] == "https://web.example.com/rabah"
    assert r_m1["has_bot_link"] is True
    assert r_m1["link_bot"] == "https://t.me/m1_bot"
    assert r_m1["social_links"]["bot_link"] == "https://t.me/m1_bot"

    r_m1_alias = client_up.get("/api/v1/landing/rabah").json()
    assert r_m1_alias["original_modirateur_id"] == "m1"
    assert r_m1_alias["effective_modirateur_id"] == "m1"
    assert r_m1_alias["link_app_web"] == "https://web.example.com/rabah"
    assert r_m1_alias["has_app_web_link"] is True

    marketers = client_up.get("/api/v1/landing/marketers").json()["marketers"]
    assert next(m for m in marketers if m["modirateur_id"] == "m1")["utilisateur"] == "rabah"

    bootstrap_alias = client_up.get(
        "/api/v1/app/bootstrap/rabah?country=FR&language=en"
    ).json()
    assert bootstrap_alias["original_modirateur_id"] == "m1"
    assert bootstrap_alias["effective_modirateur_id"] == "m1"
    assert bootstrap_alias["social_links"]["bot_link"] == "https://t.me/m1_bot"

    repo.marketers["m1"]["link_page"] = "https://updates.example.com/m1"
    repo.marketers["00000"]["link_page"] = "https://updates.example.com/default"
    repo.marketers["m1"]["subscription_app"] = (
        datetime.now(ALGIERS_TZ) - timedelta(days=1)
    ).isoformat()
    fallback_bootstrap = client_up.get(
        "/api/v1/app/bootstrap/m1?country=FR&language=en"
    ).json()
    assert fallback_bootstrap["effective_modirateur_id"] == "00000"
    assert fallback_bootstrap["link_page"] == "https://updates.example.com/m1"
    assert fallback_bootstrap["social_links"]["bot_link"] == "https://t.me/default_bot"

    synced_alias_user = client_up.post(
        "/api/v1/app/users/sync",
        json={
            "modirateur_id": "rabah",
            "android_id": "alias-device",
            "user_name": "Alias User",
            "country": "FR",
            "language": "en",
        },
    ).json()
    assert synced_alias_user["user"]["modirateur_id"] == "m1"
    first_app_user = synced_alias_user["user"]
    assert len(first_app_user["user_id"]) == 10
    assert first_app_user["user_id"].isdigit()
    assert datetime.fromisoformat(first_app_user["created_at"]).tzinfo is not None

    synced_again = client_up.post(
        "/api/v1/app/users/sync",
        json={
            "modirateur_id": "rabah",
            "android_id": "alias-device",
            "user_name": "Alias User Updated",
            "country": "FR",
            "language": "en",
        },
    ).json()["user"]
    assert synced_again["user_id"] == first_app_user["user_id"]
    assert synced_again["created_at"] == first_app_user["created_at"]

    restored_for_m2 = client_up.post(
        "/api/v1/app/users/restore",
        json={"modirateur_id": "m2", "android_id": "alias-device"},
    )
    assert restored_for_m2.status_code == 200
    assert restored_for_m2.json()["user"] == {
        "user_name": "Alias User Updated",
        "language": "en",
        "country": "FR",
    }
    assert len(repo.users_app) == 2
    assert repo.users_app[("m1", "alias-device")]["modirateur_id"] == "m1"
    assert repo.users_app[("m2", "alias-device")]["modirateur_id"] == "m2"
    app_user_ids = {
        repo.users_app[("m1", "alias-device")]["user_id"],
        repo.users_app[("m2", "alias-device")]["user_id"],
    }
    assert len(app_user_ids) == 1
    assert all(value.isdigit() and len(value) == 10 for value in app_user_ids)
    assert (
        repo.users_app[("m1", "alias-device")]["created_at"]
        != repo.users_app[("m2", "alias-device")]["created_at"]
    )
    assert repo.users_app[("m2", "alias-device")]["request_today"] == 0
    assert repo.users_app[("m2", "alias-device")]["request_lastday"] == 0
    assert repo.users_app[("m2", "alias-device")]["request_thismonth"] == 0
    assert repo.users_app[("m2", "alias-device")]["requests_lastmonth"] == 0
    assert all(
        repo.users_app[key]["created_at"].tzinfo is not None
        for key in (("m1", "alias-device"), ("m2", "alias-device"))
    )

    for marketer_id in ("m1", "m2"):
        browser_sync = client_up.post(
            "/api/v1/app/users/sync",
            json={
                "modirateur_id": marketer_id,
                "android_id": "browser-device",
                "user_name": "Browser User",
                "country": "DZ",
                "language": "ar",
            },
        )
        assert browser_sync.status_code == 200
    assert len(repo.users_app) == 4
    assert ("m1", "browser-device") in repo.users_app
    assert ("m2", "browser-device") in repo.users_app

    r_m2 = client_up.get("/api/v1/landing/m2").json()
    assert r_m2["effective_modirateur_id"] == "m2"  # App active so stays on m2!
    assert r_m2["has_app_link"] is True
    assert r_m2["has_app_web_link"] is False
    assert r_m2["has_bot_link"] is False
    assert r_m2["link_bot"] == ""


def test_url_parser_security_and_telegram_configurable_buttons():
    """Verify URL extraction, encryption, password hashing, and Telegram button auto-detection."""
    assert extract_aliexpress_url("Check https://www.aliexpress.com/item/1005001234567.html!") == (
        "https://www.aliexpress.com/item/1005001234567.html"
    )
    assert extract_aliexpress_url("https://google.com/foo") is None
    assert extract_product_id_from_redirect(
        "https://star.aliexpress.com/share/share.htm?redirectUrl=https%3A%2F%2Fwww.aliexpress.com%2Fitem%2F1005007654321.html"
    ) == "1005007654321"

    cipher = CredentialCipher("super-secret-master-key")
    enc = cipher.encrypt("my-bot-token")
    assert enc != "my-bot-token" and cipher.decrypt(enc) == "my-bot-token"
    assert cipher.decrypt("plain_ali_affiliate_token") == "plain_ali_affiliate_token"

    hashed = hash_password("hunter2")
    assert verify_password("hunter2", hashed) is True
    assert verify_password("wrong", hashed) is False

    markup, cb_map = build_configured_inline_buttons(
        {
            "name_button_1": "القناة",
            "message_button_1": "https://t.me/channel",
            "name_button_2": "مساعدة",
            "message_button_2": "أرسل رابط المنتج للحصول على الكوبونات",
            "name_button_3": "",  # Empty -> hidden
            "message_button_3": "ignored",
        },
        "ar",
    )
    assert markup is not None
    assert len(markup.inline_keyboard) == 2
    assert markup.inline_keyboard[0][0].url == "https://t.me/channel"
    assert markup.inline_keyboard[1][0].callback_data == "cfgbtn:ar:2"
    assert cb_map["cfgbtn:ar:2"] == "أرسل رابط المنتج للحصول على الكوبونات"


@pytest.mark.asyncio
async def test_offer_id_query_filters_country_inside_database():
    connection = SimpleNamespace(fetch=AsyncMock(return_value=[{"id": 12}, {"id": 7}]))

    class Acquire:
        async def __aenter__(self):
            return connection

        async def __aexit__(self, exc_type, exc, traceback):
            return False

    repository = PlatformRepository(SimpleNamespace(acquire=lambda: Acquire()))

    ids = await repository.list_offer_ids_for_marketer("m1", " fr ")

    assert ids == [12, 7]
    sql, marketer_id, country_code = connection.fetch.await_args.args
    assert 'SELECT o."id"' in sql
    assert 'o."modirateur_id" = $1' in sql
    assert "unnest" in sql
    assert "o.\"country\"" in sql
    assert 'ORDER BY o."position" DESC NULLS LAST, o."id" ASC' in sql
    assert marketer_id == "m1"
    assert country_code == "FR"


def test_reply_keyboard_keeps_top_offers_on_first_row_and_adds_optional_buttons():
    markup = build_top_offers_reply_keyboard(
        "ar",
        {
            "name_button_markup_1": "قناة المسوق",
            "message_button_markup_1": "تابع قناتنا",
            "name_button_markup_2": "زر بدون محتوى",
            "name_button_markup_3": "زر ثالث",
            "message_button_markup_3": "محتوى ثالث",
        },
    )

    assert markup.is_persistent is False
    assert markup.resize_keyboard is True
    assert markup.one_time_keyboard is False
    assert [[button.text for button in row] for row in markup.keyboard] == [
        ["أبرز العروض"],
        ["قناة المسوق", "زر ثالث"],
    ]


@pytest.mark.asyncio
async def test_reply_keyboard_button_sends_configured_text_and_image():
    repo = FakeRepository()
    repo.design_bot[("m1", "ar")] = {
        "modirateur_id": "m1",
        "language": "ar",
        "name_button_markup_1": "معلومات الشحن",
        "message_button_markup_1": "الشحن متاح إلى الجزائر",
        "img_button_markup_1": "https://cdn.example.com/shipping.png",
    }
    resolver = SubscriptionResolver(repo, CredentialCipher(""), PlatformCache())
    handlers = MarketerBotHandlers(
        modirateur_id="m1",
        repo=repo,
        resolver=resolver,
        product_service=None,
        offer_service=None,
    )
    bot = SimpleNamespace(send_photo=AsyncMock(), send_message=AsyncMock())
    context = SimpleNamespace(bot=bot, user_data={})
    update = SimpleNamespace(
        message=SimpleNamespace(text="معلومات الشحن", chat_id=42),
        effective_user=SimpleNamespace(id=9, full_name="Test User"),
    )

    repo.design_bot[("m1", "ar")]["img_button_markup_1"] = "not-a-valid-image-url"
    await handlers.handle_text_message(update, context)
    bot.send_photo.assert_not_awaited()
    bot.send_message.assert_awaited_once()
    fallback = bot.send_message.await_args.kwargs
    assert fallback["chat_id"] == 42
    assert fallback["text"] == "الشحن متاح إلى الجزائر"
    assert "reply_markup" not in fallback

    bot.send_message.reset_mock()
    repo.design_bot[("m1", "ar")]["img_button_markup_1"] = (
        "https://cdn.example.com/shipping.png"
    )
    await handlers.handle_text_message(update, context)

    bot.send_photo.assert_awaited_once()
    sent = bot.send_photo.await_args.kwargs
    assert sent["chat_id"] == 42
    assert sent["photo"] == "https://cdn.example.com/shipping.png"
    assert sent["caption"] == "الشحن متاح إلى الجزائر"
    assert "reply_markup" not in sent
    bot.send_message.assert_not_awaited()


def test_product_button_defaults_and_template_placeholders():
    markup_ar, callbacks_ar = build_configured_inline_buttons(
        None, "ar", include_product_details=True
    )
    markup_en, callbacks_en = build_configured_inline_buttons(
        None, "en", include_product_details=True
    )

    assert markup_ar is None
    assert markup_en is None
    assert callbacks_ar == {}
    assert callbacks_en == {}
    assert DEFAULT_PRODUCT_DETAILS_BUTTON_AR.index("🚚 رسوم الشحن: {shipping_fees}") > DEFAULT_PRODUCT_DETAILS_BUTTON_AR.index("✅ السعر النهائي: {finalPrice}")
    assert DEFAULT_PRODUCT_DETAILS_BUTTON_EN.index("🚚 Shipping fee: {shipping_fees}") > DEFAULT_PRODUCT_DETAILS_BUTTON_EN.index("✅ Final price: {finalPrice}")
    assert "{offers}" not in DEFAULT_PRODUCT_BOT_TEMPLATE_AR
    assert "{offers}" not in DEFAULT_PRODUCT_BOT_TEMPLATE_EN
    for token in (
        "{coin_link}",
        "{direct_link}",
        "{super_link}",
        "{big_save_link}",
        "{limited_link}",
        "{potential_link}",
        "{bundle_direct_link}",
        "{bundle_page_link}",
    ):
        assert token in DEFAULT_PRODUCT_BOT_TEMPLATE_AR
        assert token in DEFAULT_PRODUCT_BOT_TEMPLATE_EN

    link_keys = (
        "coin_link",
        "direct_link",
        "super_link",
        "big_save_link",
        "limited_link",
        "potential_link",
        "bundle_direct_link",
        "bundle_page_link",
    )
    offers = [
        {
            "key": key,
            "name_ar": f"اسم {key}",
            "name_en": f"Name {key}",
            "link": f"https://example.com/{key}",
        }
        for key in link_keys
    ]
    rendered_links = render_template(
        "\n".join(f"{{{key}}}" for key in link_keys),
        {"offers": offers},
        "",
    )
    assert rendered_links.splitlines() == [
        f"https://example.com/{key}" for key in link_keys
    ]

    rendered = render_template(
        DEFAULT_PRODUCT_DETAILS_BUTTON_AR,
        {
            "price": "10 EUR",
            "original_price": "20 EUR",
            "final_price": "8 EUR",
            "discount": "50%",
            "orders": "100",
            "coupon_value": "2 €",
            "promo_codes": ["SAVE2"],
            "store_name": "Example Store",
            "evaluate_rate": "95%",
            "shop_url": "https://example.com/store",
            "category_name": "Main category",
            "first_level_category_name": "Subcategory",
            "shipping_fees": "3.26 USD",
        },
        "",
    )
    assert "Example Store" in rendered
    assert "Main category" in rendered
    assert "Subcategory" in rendered
    assert "🚚 رسوم الشحن: 3.26 USD" in rendered
    assert "https://example.com/store" in rendered
    assert "{price}" not in rendered
    assert "{first_level_category_name}" not in rendered


@pytest.mark.asyncio
async def test_product_button_callback_renders_custom_and_default_keywords():
    repo = FakeRepository()
    repo.design_bot[("m1", "ar")] = {
        "modirateur_id": "m1",
        "language": "ar",
        "message_button_2": "السعر {price} — الفئة {category_name}/{first_level_category_name}",
    }
    resolver = SubscriptionResolver(repo, CredentialCipher(""), PlatformCache())
    handlers = MarketerBotHandlers(
        modirateur_id="m1",
        repo=repo,
        resolver=resolver,
        product_service=None,
        offer_service=None,
    )
    query = SimpleNamespace(
        data="cfgbtn:ar:2",
        answer=AsyncMock(),
        message=SimpleNamespace(chat_id=42, message_id=7),
    )
    context = SimpleNamespace(
        user_data={
            "product_button_contexts": {
                "42:7": {
                    "price": "10 EUR",
                    "original_price": "20 EUR",
                    "final_price": "8 EUR",
                    "discount": "50%",
                    "orders": "100",
                    "coupon_value": "2 €",
                    "promo_codes": ["SAVE2"],
                    "store_name": "Example Store",
                    "evaluate_rate": "95%",
                    "shop_url": "https://example.com/store",
                    "category_name": "Main",
                    "first_level_category_name": "Sub",
                }
            }
        },
        bot=SimpleNamespace(send_message=AsyncMock()),
    )
    update = SimpleNamespace(callback_query=query)

    await handlers.handle_configured_button_callback(update, context)
    context.bot.send_message.assert_awaited_once_with(
        chat_id=42,
        text="السعر 10 EUR — الفئة Main/Sub",
    )

    query.data = "cfgbtn:ar:1"
    context.bot.send_message.reset_mock()
    await handlers.handle_configured_button_callback(update, context)
    context.bot.send_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_product_button_fetches_missing_data_with_temporary_loader():
    repo = FakeRepository()
    repo.design_bot[("m1", "ar")] = {
        "modirateur_id": "m1",
        "language": "ar",
        "message_button_2": "السعر {price}",
    }
    resolver = SubscriptionResolver(repo, CredentialCipher(""), PlatformCache())
    product_service = SimpleNamespace(
        process_product_url=AsyncMock(
            return_value={
                "price": "12 USD",
                "_loaded_api_fields": [
                    "sale_price",
                    "app_sale_price",
                    "target_sale_price",
                    "target_sale_price_currency",
                ],
                "_loaded_offer_keys": [],
                "_shipping_fee_loaded": False,
                "offers": [],
            }
        )
    )
    handlers = MarketerBotHandlers(
        modirateur_id="m1",
        repo=repo,
        resolver=resolver,
        product_service=product_service,
        offer_service=None,
    )
    query = SimpleNamespace(
        data="cfgbtn:ar:2",
        answer=AsyncMock(),
        from_user=SimpleNamespace(id=123),
        message=SimpleNamespace(chat_id=42, message_id=7),
    )
    context = SimpleNamespace(
        user_data={
            "product_button_contexts": {
                "42:7": {
                    "canonical_url": "https://www.aliexpress.com/item/100500111222333.html",
                    "country": "DZ",
                    "price": "N/A",
                    "offers": [],
                    "_loaded_api_fields": ["product_title"],
                    "_loaded_offer_keys": [],
                    "_shipping_fee_loaded": False,
                }
            }
        },
        bot=SimpleNamespace(
            send_message=AsyncMock(
                side_effect=[
                    SimpleNamespace(message_id=99),
                    SimpleNamespace(message_id=100),
                ]
            ),
            delete_message=AsyncMock(),
        ),
    )
    update = SimpleNamespace(callback_query=query)

    await handlers.handle_configured_button_callback(update, context)

    product_service.process_product_url.assert_awaited_once()
    assert (
        product_service.process_product_url.await_args.kwargs["message_template"]
        == "السعر {price}"
    )
    assert context.bot.send_message.await_args_list[0].kwargs["text"] == (
        "⏳ جاري جلب المزيد من التفاصيل…"
    )
    assert context.bot.send_message.await_args_list[1].kwargs["text"] == "السعر 12 USD"
    context.bot.delete_message.assert_awaited_once_with(
        chat_id=42,
        message_id=99,
    )

    context.bot.send_message.reset_mock()
    context.bot.send_message.side_effect = None
    context.bot.send_message.return_value = SimpleNamespace(message_id=100)
    context.bot.delete_message.reset_mock()
    await handlers.handle_configured_button_callback(update, context)
    product_service.process_product_url.assert_awaited_once()
    context.bot.send_message.assert_awaited_once_with(
        chat_id=42,
        text="السعر 12 USD",
    )
    context.bot.delete_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_button_image_is_optional_and_invalid_images_fall_back_to_text():
    repo = FakeRepository()
    design_bot = {
        "modirateur_id": "m1",
        "language": "ar",
        "message_button_2": "معلومات إضافية للزر",
        "img_button_2": "ftp://invalid.example/image.png",
    }
    repo.design_bot[("m1", "ar")] = design_bot
    resolver = SubscriptionResolver(repo, CredentialCipher(""), PlatformCache())
    handlers = MarketerBotHandlers(
        modirateur_id="m1",
        repo=repo,
        resolver=resolver,
        product_service=None,
        offer_service=None,
    )
    query = SimpleNamespace(
        data="cfgbtn:ar:2",
        answer=AsyncMock(),
        message=SimpleNamespace(chat_id=42, message_id=7),
    )
    bot = SimpleNamespace(
        send_photo=AsyncMock(),
        send_message=AsyncMock(),
    )
    update = SimpleNamespace(callback_query=query)
    context = SimpleNamespace(user_data={}, bot=bot)

    assert is_valid_image_url("https://cdn.example.com/image.png")
    assert not is_valid_image_url("ftp://cdn.example.com/image.png")
    assert not is_valid_image_url("not a url")

    await handlers.handle_configured_button_callback(update, context)
    bot.send_photo.assert_not_awaited()
    bot.send_message.assert_awaited_once_with(
        chat_id=42,
        text="معلومات إضافية للزر",
    )

    design_bot["img_button_2"] = "https://cdn.example.com/image.png"
    bot.send_message.reset_mock()
    await handlers.handle_configured_button_callback(update, context)
    bot.send_photo.assert_awaited_once_with(
        chat_id=42,
        photo="https://cdn.example.com/image.png",
        caption="معلومات إضافية للزر",
    )
    bot.send_message.assert_not_awaited()

    bot.send_photo.reset_mock(side_effect=True)
    bot.send_photo.side_effect = RuntimeError("image unavailable")
    bot.send_message.reset_mock()
    await handlers.handle_configured_button_callback(update, context)
    bot.send_message.assert_awaited_once_with(
        chat_id=42,
        text="معلومات إضافية للزر",
    )

    design_bot["message_button_5"] = "محتوى الزر الخامس"
    design_bot["img_button_5"] = "https://cdn.example.com/button-five.png"
    query.data = "cfgbtn:ar:5"
    bot.send_photo.reset_mock(side_effect=True)
    bot.send_message.reset_mock()
    await handlers.handle_configured_button_callback(update, context)
    bot.send_photo.assert_awaited_once_with(
        chat_id=42,
        photo="https://cdn.example.com/button-five.png",
        caption="محتوى الزر الخامس",
    )
    bot.send_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_first_start_persists_defaults_to_the_bot_marketers_records():
    repo = FakeRepository()
    handlers = MarketerBotHandlers(
        modirateur_id="new-marketer",
        repo=repo,
        resolver=None,
        product_service=None,
        offer_service=None,
    )
    update = SimpleNamespace(
        message=SimpleNamespace(reply_text=AsyncMock()),
        effective_user=None,
    )
    context = SimpleNamespace(user_data={})

    await handlers.handle_start(update, context)

    marketer = repo.marketers["new-marketer"]
    design_bot_ar = repo.design_bot[("new-marketer", "ar")]
    design_bot_en = repo.design_bot[("new-marketer", "en")]
    assert marketer["design_text_offer_ar"] == DEFAULT_OFFER_TEMPLATE_AR
    assert marketer["design_text_offer_en"] == DEFAULT_OFFER_TEMPLATE_EN
    assert design_bot_ar["message_start"] == DEFAULT_BOT_WELCOME_AR
    assert design_bot_en["message_start"] == DEFAULT_BOT_WELCOME_EN
    assert design_bot_ar["message_offers"] == DEFAULT_PRODUCT_BOT_TEMPLATE_AR
    assert design_bot_en["message_offers"] == DEFAULT_PRODUCT_BOT_TEMPLATE_EN
    assert design_bot_ar["message_invalid_input"] == DEFAULT_BOT_INVALID_INPUT_AR
    assert design_bot_en["message_invalid_input"] == DEFAULT_BOT_INVALID_INPUT_EN
    assert design_bot_ar["message_searching_offers"] == DEFAULT_BOT_SEARCHING_OFFERS_AR
    assert design_bot_en["message_searching_offers"] == DEFAULT_BOT_SEARCHING_OFFERS_EN
    assert design_bot_ar["message_invalid_product_link"] == DEFAULT_BOT_INVALID_PRODUCT_LINK_AR
    assert design_bot_en["message_invalid_product_link"] == DEFAULT_BOT_INVALID_PRODUCT_LINK_EN
    assert design_bot_ar["message_product_error"] == DEFAULT_BOT_PRODUCT_ERROR_AR
    assert design_bot_en["message_product_error"] == DEFAULT_BOT_PRODUCT_ERROR_EN
    assert not design_bot_ar.get("name_button_1")
    assert not design_bot_en.get("name_button_1")
    assert not design_bot_ar.get("message_button_1")
    assert not design_bot_en.get("message_button_1")

    design_bot_ar["message_button_1"] = PREVIOUS_DEFAULT_PRODUCT_DETAILS_BUTTON_AR
    design_bot_en["message_button_1"] = PREVIOUS_DEFAULT_PRODUCT_DETAILS_BUTTON_EN
    await handlers._ensure_marketer_bot_defaults("new-marketer")
    assert design_bot_ar["message_button_1"] == PREVIOUS_DEFAULT_PRODUCT_DETAILS_BUTTON_AR
    assert design_bot_en["message_button_1"] == PREVIOUS_DEFAULT_PRODUCT_DETAILS_BUTTON_EN

    design_bot_ar["message_button_1"] = "قالب تفاصيل مخصص"
    await handlers._ensure_marketer_bot_defaults("new-marketer")
    assert design_bot_ar["message_button_1"] == "قالب تفاصيل مخصص"

    design_bot_ar["message_offers"] = "قالب مخصص"
    marketer["design_text_offer_ar"] = "قالب عروض مخصص"
    await handlers.handle_start(update, context)
    assert design_bot_ar["message_offers"] == "قالب مخصص"
    assert marketer["design_text_offer_ar"] == "قالب عروض مخصص"


@pytest.mark.asyncio
async def test_product_flow_messages_use_configured_design_bot_columns():
    repo = FakeRepository()
    repo.design_bot[("m1", "ar")] = {
        "modirateur_id": "m1",
        "language": "ar",
        "message_offers": "Codes: {cod_1}\n{coupons_summary}",
        "message_invalid_input": "رسالة رابط مخصصة",
        "message_searching_offers": "رسالة بحث مخصصة",
        "message_invalid_product_link": "رسالة رابط غير صالح مخصصة",
        "message_product_error": "رسالة خطأ مخصصة",
    }
    resolver = SubscriptionResolver(repo, CredentialCipher(""), PlatformCache())
    product_service = SimpleNamespace(
        process_product_url=AsyncMock(side_effect=InvalidAliExpressUrlError())
    )
    handlers = MarketerBotHandlers(
        modirateur_id="m1",
        repo=repo,
        resolver=resolver,
        product_service=product_service,
        offer_service=None,
    )
    bot = SimpleNamespace(
        send_message=AsyncMock(return_value=SimpleNamespace(message_id=1)),
        delete_message=AsyncMock(),
    )
    context = SimpleNamespace(bot=bot, user_data={})
    user = SimpleNamespace(id=77, full_name="Ali")
    incoming_message = SimpleNamespace(
        text="not an AliExpress link",
        chat_id=42,
        reply_text=AsyncMock(),
    )

    await handlers.handle_text_message(
        SimpleNamespace(
            message=incoming_message,
            effective_user=user,
        ),
        context,
    )
    incoming_message.reply_text.assert_awaited_once_with("رسالة رابط مخصصة")

    bot.send_message.reset_mock()
    await handlers._process_single_link(
        chat_id=42,
        user_id="77",
        user_name="Ali",
        url="https://aliexpress.com/item/123.html",
        lang="ar",
        country="DZ",
        design_bot=repo.design_bot[("m1", "ar")],
        context=context,
    )
    assert [call.kwargs["text"] for call in bot.send_message.await_args_list] == [
        "رسالة بحث مخصصة",
        "رسالة رابط غير صالح مخصصة",
    ]

    bot.send_message.reset_mock()
    product_service.process_product_url.side_effect = RuntimeError("processing failed")
    await handlers._process_single_link(
        chat_id=42,
        user_id="77",
        user_name="Ali",
        url="https://aliexpress.com/item/123.html",
        lang="ar",
        country="DZ",
        design_bot=repo.design_bot[("m1", "ar")],
        context=context,
    )
    assert [call.kwargs["text"] for call in bot.send_message.await_args_list] == [
        "رسالة بحث مخصصة",
        "رسالة خطأ مخصصة",
    ]

    bot.send_message.reset_mock()
    product_service.process_product_url.side_effect = None
    product_service.process_product_url.return_value = {
        "promo_codes": ["BEST&CODE"],
        "coupons_summary": "2/10$ => OTHER-A, OTHER-B",
    }
    await handlers._process_single_link(
        chat_id=42,
        user_id="77",
        user_name="Ali",
        url="https://aliexpress.com/item/123.html",
        lang="ar",
        country="DZ",
        design_bot=repo.design_bot[("m1", "ar")],
        context=context,
    )
    sent_product_message = bot.send_message.await_args_list[1].kwargs
    assert sent_product_message["parse_mode"] == "HTML"
    assert "<code>BEST&amp;CODE</code>" in sent_product_message["text"]
    assert "<code>OTHER-A</code>, <code>OTHER-B</code>" in sent_product_message["text"]


def test_bot_menu_commands_include_localized_start():
    arabic = build_bot_menu_commands("ar")
    english = build_bot_menu_commands("en")
    assert [command.command for command in arabic] == ["start", "language", "country", "coupons"]
    assert [command.command for command in english] == ["start", "language", "country", "coupons"]
    assert arabic[0].description == "إعادة تشغيل البوت"
    assert english[0].description == "Restart bot"
    assert arabic[1].description == "تغيير اللغة"
    assert english[1].description == "Change language"


@pytest.mark.asyncio
async def test_localized_bot_menu_is_published_for_default_ar_and_en():
    bot = SimpleNamespace(set_my_commands=AsyncMock())
    await configure_bot_menu(bot)

    assert bot.set_my_commands.await_count == 3
    for call in bot.set_my_commands.await_args_list:
        assert [command.command for command in call.args[0]] == [
            "start",
            "language",
            "country",
            "coupons",
        ]


@pytest.mark.asyncio
async def test_onboarding_shows_keyboard_cue_only_after_language_and_country():
    repo = FakeRepository()
    handlers = MarketerBotHandlers(
        modirateur_id="m1",
        repo=repo,
        resolver=SubscriptionResolver(repo, CredentialCipher(""), PlatformCache()),
        product_service=None,
        offer_service=None,
    )
    query = SimpleNamespace(
        data="onboard:country:DZ",
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(chat_id=42),
    )
    bot = SimpleNamespace(
        send_message=AsyncMock(),
        set_my_commands=AsyncMock(),
    )
    context = SimpleNamespace(user_data={"pending_language": "ar"}, bot=bot)

    await handlers.handle_country_callback(
        SimpleNamespace(
            callback_query=query,
            effective_user=SimpleNamespace(
                id=77,
                first_name="Ali",
                last_name="",
                username="ali",
            ),
            effective_chat=SimpleNamespace(id=42, type="private"),
        ),
        context,
    )

    assert bot.send_message.await_count == 2
    welcome, keyboard_cue = [
        call.kwargs for call in bot.send_message.await_args_list
    ]
    assert "👇" not in welcome["text"]
    assert "reply_markup" not in welcome
    assert keyboard_cue["text"] == "👇"
    assert keyboard_cue["reply_markup"].is_persistent is False


@pytest.mark.asyncio
async def test_top_offers_fetch_next_once_and_reuse_cached_previous_page():
    repo = FakeRepository()
    await repo.upsert_bot_user("m1", "77", "Ali", "ar", "DZ")
    resolver = SubscriptionResolver(repo, CredentialCipher(""), PlatformCache())
    details_calls: List[int] = []

    async def get_details(**kwargs):
        offer_id = kwargs["offer_id"]
        details_calls.append(offer_id)
        return {
            "share_text": f"عرض رقم {offer_id} TEST-CODE",
            "promo_codes": ["TEST-CODE"],
            "image_url": f"https://cdn.example.com/{offer_id}.jpg",
        }

    offer_service = SimpleNamespace(
        list_offer_ids=AsyncMock(return_value=[101, 102]),
        get_offer_details_by_id=AsyncMock(side_effect=get_details),
    )
    handlers = MarketerBotHandlers(
        modirateur_id="m1",
        repo=repo,
        resolver=resolver,
        product_service=None,
        offer_service=offer_service,
    )
    first_message = SimpleNamespace(
        chat_id=77,
        message_id=900,
        photo=[SimpleNamespace(file_id="telegram-photo-101")],
    )
    bot = SimpleNamespace(
        send_photo=AsyncMock(return_value=first_message),
        send_message=AsyncMock(),
    )
    context = SimpleNamespace(bot=bot, user_data={})

    await handlers._send_top_offers_page(
        chat_id=77,
        user_id="77",
        lang="ar",
        country="DZ",
        index=0,
        context=context,
        edit_message=None,
    )
    assert details_calls == [101]
    assert offer_service.list_offer_ids.await_count == 1
    assert bot.send_photo.await_args.kwargs["parse_mode"] == "HTML"
    assert "<code>TEST-CODE</code>" in bot.send_photo.await_args.kwargs["caption"]

    current_message = SimpleNamespace(
        chat_id=77,
        message_id=900,
        photo=[SimpleNamespace(file_id="telegram-photo-101")],
    )
    next_query = SimpleNamespace(
        data="topoffer:next:0",
        answer=AsyncMock(),
        message=current_message,
        edit_message_media=AsyncMock(return_value=current_message),
        edit_message_text=AsyncMock(),
    )
    update = SimpleNamespace(
        callback_query=next_query,
        effective_user=SimpleNamespace(id=77),
    )
    await handlers.handle_top_offers_nav(update, context)
    assert details_calls == [101, 102]
    assert offer_service.list_offer_ids.await_count == 1
    assert next_query.edit_message_media.await_count == 1

    previous_query = SimpleNamespace(
        data="topoffer:prev:1",
        answer=AsyncMock(),
        message=current_message,
        edit_message_media=AsyncMock(return_value=current_message),
        edit_message_text=AsyncMock(),
    )
    update.callback_query = previous_query
    await handlers.handle_top_offers_nav(update, context)

    assert details_calls == [101, 102]
    assert offer_service.get_offer_details_by_id.await_count == 2
    assert offer_service.list_offer_ids.await_count == 1
    reused_image = previous_query.edit_message_media.await_args.kwargs["media"]
    assert reused_image.media == "telegram-photo-101"


@pytest.mark.asyncio
async def test_top_offer_photo_edit_failure_replaces_stale_photo_with_text():
    repo = FakeRepository()
    await repo.upsert_bot_user("m1", "77", "Ali", "ar", "DZ")
    resolver = SubscriptionResolver(repo, CredentialCipher(""), PlatformCache())
    offer_service = SimpleNamespace(
        list_offer_ids=AsyncMock(return_value=[101, 102]),
        get_offer_details_by_id=AsyncMock(
            side_effect=[
                {"share_text": "العرض الأول", "image_url": "https://cdn.example.com/1.jpg"},
                {"share_text": "العرض الثاني", "image_url": "https://cdn.example.com/2.jpg"},
            ]
        ),
    )
    handlers = MarketerBotHandlers(
        modirateur_id="m1",
        repo=repo,
        resolver=resolver,
        product_service=None,
        offer_service=offer_service,
    )
    first_message = SimpleNamespace(
        chat_id=77,
        message_id=901,
        photo=[SimpleNamespace(file_id="telegram-photo-101")],
    )
    replacement_message = SimpleNamespace(
        chat_id=77,
        message_id=902,
        photo=[],
    )
    bot = SimpleNamespace(
        send_photo=AsyncMock(return_value=first_message),
        send_message=AsyncMock(return_value=replacement_message),
    )
    context = SimpleNamespace(bot=bot, user_data={})

    await handlers._send_top_offers_page(
        chat_id=77,
        user_id="77",
        lang="ar",
        country="DZ",
        index=0,
        context=context,
        edit_message=None,
    )
    old_message = SimpleNamespace(
        chat_id=77,
        message_id=901,
        photo=[SimpleNamespace(file_id="telegram-photo-101")],
        delete=AsyncMock(),
    )
    next_query = SimpleNamespace(
        data="topoffer:next:0",
        answer=AsyncMock(),
        message=old_message,
        edit_message_media=AsyncMock(side_effect=RuntimeError("image unavailable")),
        edit_message_text=AsyncMock(),
    )

    await handlers.handle_top_offers_nav(
        SimpleNamespace(
            callback_query=next_query,
            effective_user=SimpleNamespace(id=77),
        ),
        context,
    )

    assert bot.send_message.await_count == 1
    assert bot.send_message.await_args.kwargs["text"] == "العرض الثاني\n\n(2 / 2)"
    assert bot.send_message.await_args.kwargs["reply_markup"] is not None
    old_message.delete.assert_awaited_once()
    assert "77:902" in context.user_data["top_offer_sessions"]


@pytest.mark.asyncio
async def test_language_and_country_commands_preserve_the_other_setting():
    repo = FakeRepository()
    await repo.upsert_bot_user("m1", "77", "Ali", "ar", "FR")
    handlers = MarketerBotHandlers(
        modirateur_id="m1",
        repo=repo,
        resolver=None,
        product_service=None,
        offer_service=None,
    )
    tg_user = SimpleNamespace(id=77, first_name="Ali", last_name="", username="ali")
    command_message = SimpleNamespace(reply_text=AsyncMock())
    private_chat = SimpleNamespace(id=77, type="private")
    update = SimpleNamespace(
        message=command_message,
        effective_user=tg_user,
        effective_chat=private_chat,
    )
    context = SimpleNamespace(
        bot=SimpleNamespace(
            send_message=AsyncMock(),
            set_my_commands=AsyncMock(),
        )
    )

    await handlers.handle_language_command(update, context)
    language_markup = command_message.reply_text.await_args.kwargs["reply_markup"]
    assert language_markup.inline_keyboard[0][0].callback_data == "settings:language:ar"

    language_query = SimpleNamespace(
        data="settings:language:en",
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(chat_id=77, delete=AsyncMock()),
    )
    await handlers.handle_settings_language_callback(
        SimpleNamespace(
            callback_query=language_query,
            effective_user=tg_user,
            effective_chat=private_chat,
        ),
        context,
    )
    assert repo.users_bot[("m1", "77")]["language"] == "en"
    assert repo.users_bot[("m1", "77")]["country"] == "FR"
    assert "English" in context.bot.send_message.await_args.kwargs["text"]
    assert "👇" not in context.bot.send_message.await_args.kwargs["text"]
    assert context.bot.send_message.await_args.kwargs["reply_markup"].keyboard
    language_query.message.delete.assert_awaited_once()
    menu_call = context.bot.set_my_commands.await_args
    assert [command.command for command in menu_call.args[0]] == [
        "start",
        "language",
        "country",
        "coupons",
    ]
    assert menu_call.kwargs["scope"].chat_id == 77
    assert menu_call.args[0][1].description == "Change language"

    await handlers.handle_country_command(update, context)
    country_markup = command_message.reply_text.await_args.kwargs["reply_markup"]
    assert country_markup.inline_keyboard[0][0].callback_data.startswith("settings:country:")

    country_query = SimpleNamespace(
        data="settings:country:US",
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(chat_id=77, delete=AsyncMock()),
    )
    context.bot.send_message.reset_mock()
    await handlers.handle_settings_country_callback(
        SimpleNamespace(
            callback_query=country_query,
            effective_user=tg_user,
            effective_chat=private_chat,
        ),
        context,
    )
    assert repo.users_bot[("m1", "77")]["language"] == "en"
    assert repo.users_bot[("m1", "77")]["country"] == "US"
    assert "US" in context.bot.send_message.await_args.kwargs["text"]
    assert "👇" not in context.bot.send_message.await_args.kwargs["text"]
    assert context.bot.send_message.await_args.kwargs["reply_markup"].keyboard
    country_query.message.delete.assert_awaited_once()


@pytest.mark.asyncio
async def test_coupons_command_shows_only_current_marketer_and_country():
    repo = FakeRepository()
    repo.coupons = [
        row for row in repo.coupons if row.get("modirateur_id") == "00000"
    ]
    repo.coupons.extend([
        {
            "modirateur_id": "m1",
            "country": "FR",
            "code_value": "3/20€",
            "code_1": "FRSAVE",
            "code_2": "",
            "code_3": "",
        },
        {
            "modirateur_id": "m2",
            "country": "FR",
            "code_value": "5/30€",
            "code_1": "OTHERFR",
            "code_2": "",
            "code_3": "",
        },
    ])
    await repo.upsert_bot_user("m1", "77", "Ali", "en", "FR")
    handlers = MarketerBotHandlers(
        modirateur_id="m1",
        repo=repo,
        resolver=None,
        product_service=None,
        offer_service=None,
    )
    message = SimpleNamespace(reply_text=AsyncMock())
    update = SimpleNamespace(
        message=message,
        effective_user=SimpleNamespace(id=77),
    )

    await handlers.handle_coupons_command(update, SimpleNamespace())

    text = message.reply_text.await_args.args[0]
    assert "FRSAVE" in text
    assert "OTHERFR" not in text
    assert "C2A" not in text
