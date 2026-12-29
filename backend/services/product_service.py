"""Centralized AliExpress product processing service shared by Telegram bots and Expo apps.

Enforces:
- Single implementation of URL validation, product ID extraction, API lookup,
  scraping fallback, global + country-specific + affiliate caching, coupon selection,
  and request counter incrementing.
- Global product details cached by product_id (24h TTL) and reused across all marketers & interfaces.
- Country-dependent prices stored separately by (product_id, country) without overwriting global cache.
- Affiliate links isolated by (product_id, effective_modirateur_id, interface, tracking_id).
- Seller coupon is NEVER applied or displayed on normal product details (Section 9).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Literal, Optional

from backend.db.repositories import PlatformRepository
from backend.services.aliexpress_api import (
    TRACKING_ID_ERROR,
    AliExpressApiClient,
    ApiErrorCallback,
    PRODUCT_DETAIL_FIELDS,
    TrackingSuccessCallback,
)
from backend.services.cache import PlatformCache
from backend.services.coupons import (
    add_shipping_fee_to_final_price,
    calculate_final_price,
    find_best_coupon_with_code_fallback,
    get_coupon_codes,
    parse_numeric_price,
)
from backend.services.currency import currency_for_country
from backend.services.money import calculate_commission_cashback
from backend.services.scraper import ExternalScraperService
from backend.services.subscription import EffectiveMarketerContext, SubscriptionResolver
from backend.services.product_template import (
    OFFER_KEYS,
    ProductTemplateRequirements,
    product_template_requirements,
    template_placeholders,
)
from backend.services.url_parser import resolve_product_id_and_url

logger = logging.getLogger("backend.services.product_service")

_ALL_API_DETAIL_FIELDS = frozenset(
    field.strip() for field in PRODUCT_DETAIL_FIELDS.split(",") if field.strip()
)
_PRICE_API_FIELDS = frozenset(
    {
        "sale_price",
        "app_sale_price",
        "target_sale_price",
        "target_sale_price_currency",
    }
)
_ORIGINAL_PRICE_API_FIELDS = frozenset(
    {
        "original_price",
        "target_original_price",
        "target_original_price_currency",
    }
)
_COUNTRY_API_FIELDS = (
    _PRICE_API_FIELDS
    | _ORIGINAL_PRICE_API_FIELDS
    | {"discount", "sku_id", "tax_rate"}
)
_SHIPPING_PARAM_API_FIELDS = {
    "sku_id",
    "target_sale_price",
    "app_sale_price",
    "tax_rate",
}
_GLOBAL_API_FIELD_OUTPUTS = {
    "product_title": "title",
    "product_main_image_url": "image_url",
    "shop_name": "store_name",
    "evaluate_rate": "evaluate_rate",
    "shop_url": "shop_url",
    "first_level_category_name": "category_name",
    "second_level_category_name": "second_category_name",
    "commission_rate": "commission_rate",
    "lastest_volume": "orders",
}
def _format_shipping_fee(amount: Optional[str], currency: str) -> str:
    if amount is None:
        return "N/A"
    value = str(amount).strip()
    try:
        numeric_value = Decimal(value)
    except (InvalidOperation, ValueError):
        return "N/A"
    if not numeric_value.is_finite() or numeric_value < 0:
        return "N/A"
    if numeric_value == 0:
        return "Free Shipping"
    return f"{value} {currency}"


class InvalidAliExpressUrlError(ValueError):
    """Raised when the submitted URL is not a supported AliExpress product link."""


class ApiErrorCollector:
    """Collect request-wide API outcomes and deduplicate equivalent errors."""

    def __init__(self) -> None:
        self._seen: set[str] = set()
        self.tracking_error_seen = False
        self.original_tracking_success_seen = False

    @staticmethod
    def _key(message: str) -> str:
        normalized = " ".join((message or "").split()).casefold()
        if TRACKING_ID_ERROR.casefold() in normalized:
            return TRACKING_ID_ERROR.casefold()
        if normalized.startswith("api access frequency exceeds the limit"):
            return "api access frequency exceeds the limit"
        return normalized

    def first_occurrence(self, message: str) -> bool:
        key = self._key(message)
        if TRACKING_ID_ERROR.casefold() in " ".join((message or "").split()).casefold():
            self.tracking_error_seen = True
        if not key or key in self._seen:
            return False
        self._seen.add(key)
        return True

    def note_original_tracking_success(self) -> None:
        self.original_tracking_success_seen = True

    @property
    def should_clear_tracking_error(self) -> bool:
        return (
            self.original_tracking_success_seen
            and not self.tracking_error_seen
        )


class ProductService:
    """Shared product-processing orchestrator for both 'bot' and 'app' interfaces."""

    def __init__(
        self,
        repo: PlatformRepository,
        subscription_resolver: SubscriptionResolver,
        api_client: AliExpressApiClient,
        scraper: ExternalScraperService,
        cache: PlatformCache,
    ) -> None:
        self._repo = repo
        self._resolver = subscription_resolver
        self._api = api_client
        self._scraper = scraper
        self._cache = cache

    def _api_callbacks(
        self,
        ctx: EffectiveMarketerContext,
        error_collector: Optional[ApiErrorCollector] = None,
    ) -> tuple[ApiErrorCallback, TrackingSuccessCallback]:
        collector = error_collector or ApiErrorCollector()

        async def record_error(message: str) -> None:
            error_line = (message or "").replace("\r", " ").replace("\n", " ").strip()
            if not error_line or not collector.first_occurrence(error_line):
                return
            updated_log = await self._repo.append_marketer_api_error(
                ctx.effective_modirateur_id,
                error_line,
            )
            if updated_log is not None:
                ctx.marketer["messages_error"] = updated_log
            else:
                current_lines = [
                    line for line in str(ctx.marketer.get("messages_error") or "").splitlines()
                    if line.strip()
                ]
                current_lines.append(error_line)
                ctx.marketer["messages_error"] = "\n".join(current_lines)

        async def note_tracking_success() -> None:
            collector.note_original_tracking_success()

        return record_error, note_tracking_success

    async def finalize_tracking_error_state(
        self,
        ctx: EffectiveMarketerContext,
        collector: ApiErrorCollector,
    ) -> None:
        """Clear old tracking errors only after all calls in this request finish."""
        if not collector.should_clear_tracking_error:
            return

        updated_log = await self._repo.clear_marketer_tracking_id_errors(
            ctx.effective_modirateur_id,
        )
        if updated_log is not None:
            ctx.marketer["messages_error"] = updated_log
        else:
            remaining_lines = [
                line
                for line in str(ctx.marketer.get("messages_error") or "").splitlines()
                if TRACKING_ID_ERROR.casefold() not in line.casefold()
            ]
            ctx.marketer["messages_error"] = "\n".join(remaining_lines) or None

    @staticmethod
    def _has_tracking_id_error(ctx: EffectiveMarketerContext) -> bool:
        return TRACKING_ID_ERROR.casefold() in str(
            ctx.marketer.get("messages_error") or ""
        ).casefold()

    async def get_product_data_with_cache(
        self,
        *,
        product_id: str,
        country: str,
        ctx: EffectiveMarketerContext,
        language: str = "en",
        error_collector: Optional[ApiErrorCollector] = None,
        requested_api_fields: Optional[set[str]] = None,
        fetch_shipping_fee: bool = True,
    ) -> Dict[str, Any]:
        """Retrieve requested fields, filling only gaps in the shared product caches."""
        cc = (country or "DZ").strip().upper()
        global_cached = self._cache.get_global_product(product_id)
        country_price_cached = self._cache.get_country_price(product_id, cc)
        if self._has_tracking_id_error(ctx):
            # A product cached through the "default" tracking retry must not
            # hide a later successful request using the marketer's own ID.
            global_cached = None
            country_price_cached = None

        requested_fields = (
            set(_ALL_API_DETAIL_FIELDS)
            if requested_api_fields is None
            else set(requested_api_fields) & set(_ALL_API_DETAIL_FIELDS)
        )

        def loaded_fields(
            payload: Optional[Dict[str, Any]],
            *,
            global_payload: bool,
        ) -> set[str]:
            if payload is None:
                return set()
            known_fields = payload.get("_api_fields_loaded")
            if known_fields is not None:
                return set(known_fields)

            # Infer conservative coverage for legacy cache entries created before
            # field-level metadata existed.
            if global_payload:
                return {
                    api_field
                    for api_field, output_key in _GLOBAL_API_FIELD_OUTPUTS.items()
                    if payload.get(output_key) not in (None, "", "N/A", "Unknown Store")
                }

            covered: set[str] = set()
            if payload.get("price") not in (None, "", "N/A"):
                covered.update(_PRICE_API_FIELDS)
            if payload.get("original_price") not in (None, "", "N/A"):
                covered.update(_ORIGINAL_PRICE_API_FIELDS)
            if payload.get("discount") not in (None, "", "0%", "N/A"):
                covered.add("discount")
            shipping_params = payload.get("_shipping_params") or {}
            if shipping_params.get("sku_id"):
                covered.add("sku_id")
            if shipping_params.get("target_sale_price"):
                covered.update(_PRICE_API_FIELDS)
            if shipping_params.get("tax_rate") not in (None, ""):
                covered.add("tax_rate")
            return covered

        global_fields_loaded = loaded_fields(global_cached, global_payload=True)
        country_fields_loaded = loaded_fields(
            country_price_cached,
            global_payload=False,
        )
        current_fields = global_fields_loaded | country_fields_loaded
        missing_fields = requested_fields - current_fields

        on_api_error, on_tracking_success = self._api_callbacks(ctx, error_collector)
        global_payload: Dict[str, Any] = {
            "product_id": str(product_id),
            "title": "",
            "image_url": None,
            "store_name": "Unknown Store",
            "evaluate_rate": "N/A",
            "shop_url": "N/A",
            "category_name": "N/A",
            "second_category_name": "N/A",
            "commission_rate": "0%",
            "orders": "N/A",
        }
        if global_cached:
            global_payload.update(
                {
                    key: value
                    for key, value in global_cached.items()
                    if key != "_api_fields_loaded"
                }
            )

        country_payload: Dict[str, Any] = {
            "price": "N/A",
            "original_price": "N/A",
            "discount": "0%",
            "country": cc,
            "_shipping_params": {},
        }
        if country_price_cached:
            country_payload.update(
                {
                    key: value
                    for key, value in country_price_cached.items()
                    if key != "_api_fields_loaded"
                }
            )
        if not country_payload.get("_shipping_params") and global_payload.get(
            "_shipping_params"
        ):
            country_payload["_shipping_params"] = dict(
                global_payload["_shipping_params"]
            )

        def merge_response_fields(
            response_data: Dict[str, Any],
            response_fields: set[str],
        ) -> tuple[set[str], set[str]]:
            global_updates: set[str] = set()
            country_updates: set[str] = set()
            for api_field in response_fields:
                output_key = _GLOBAL_API_FIELD_OUTPUTS.get(api_field)
                if output_key:
                    global_payload[output_key] = response_data.get(output_key)
                    global_updates.add(api_field)
                elif api_field in _COUNTRY_API_FIELDS:
                    country_updates.add(api_field)
                else:
                    global_updates.add(api_field)

            if response_fields & _PRICE_API_FIELDS:
                country_payload["price"] = response_data.get("price", "N/A")
            if response_fields & _ORIGINAL_PRICE_API_FIELDS:
                country_payload["original_price"] = response_data.get(
                    "original_price",
                    "N/A",
                )
            if "discount" in response_fields:
                country_payload["discount"] = response_data.get("discount", "0%")

            shipping_params = dict(country_payload.get("_shipping_params") or {})
            response_shipping_params = response_data.get("_shipping_params") or {}
            if "sku_id" in response_fields:
                shipping_params["sku_id"] = response_shipping_params.get("sku_id", "")
            if response_fields & _PRICE_API_FIELDS:
                shipping_params["target_sale_price"] = response_shipping_params.get(
                    "target_sale_price",
                    "",
                )
            if "tax_rate" in response_fields:
                shipping_params["tax_rate"] = response_shipping_params.get(
                    "tax_rate",
                    "",
                )
            if response_fields & _SHIPPING_PARAM_API_FIELDS:
                country_payload["_shipping_params"] = shipping_params
            return global_updates, country_updates

        cache_global_updates: set[str] = set()
        cache_country_updates: set[str] = set()
        if missing_fields:
            tier1 = await self._api.get_product_details(
                product_id=product_id,
                app_key=ctx.app_key,
                app_secret=ctx.app_secret,
                tracking_id=ctx.tracking_id,
                country=cc,
                currency=currency_for_country(cc),
                fields=sorted(missing_fields),
                on_api_error=on_api_error,
                on_tracking_success=on_tracking_success,
            )
            if tier1:
                global_updates, country_updates = merge_response_fields(
                    tier1,
                    missing_fields,
                )
                cache_global_updates.update(global_updates)
                cache_country_updates.update(country_updates)
                current_fields.update(missing_fields)
            else:
                missing_global_fields = missing_fields - _COUNTRY_API_FIELDS
                if missing_global_fields:
                    tier2 = await self._api.get_product_details(
                        product_id=product_id,
                        app_key=ctx.app_key,
                        app_secret=ctx.app_secret,
                        tracking_id=ctx.tracking_id,
                        country="",
                        currency=currency_for_country(cc),
                        fields=sorted(missing_global_fields),
                        on_api_error=on_api_error,
                        on_tracking_success=on_tracking_success,
                    )
                    if tier2:
                        global_updates, _ = merge_response_fields(
                            tier2,
                            missing_global_fields,
                        )
                        cache_global_updates.update(global_updates)
                        current_fields.update(missing_global_fields)

        tracking_error_pending = self._has_tracking_id_error(ctx)
        if not tracking_error_pending:
            if cache_global_updates:
                global_fields_loaded.update(cache_global_updates)
                global_payload["_api_fields_loaded"] = sorted(global_fields_loaded)
                self._cache.set_global_product(product_id, global_payload)
            if cache_country_updates:
                country_fields_loaded.update(cache_country_updates)
                country_payload["_api_fields_loaded"] = sorted(country_fields_loaded)
                self._cache.set_country_price(product_id, cc, country_payload)

        needs_title = "product_title" in requested_fields and not global_payload.get("title")
        needs_image = (
            "product_main_image_url" in requested_fields
            and not global_payload.get("image_url")
        )
        if needs_title or needs_image:
            scraped = await self._scraper.scrape_title_and_image(product_id, lang=language)
            if needs_title and scraped.get("title"):
                global_payload["title"] = scraped["title"]
            if needs_image and scraped.get("image_url"):
                global_payload["image_url"] = scraped["image_url"]
            if not tracking_error_pending and (
                scraped.get("title") or scraped.get("image_url")
            ):
                global_payload["_api_fields_loaded"] = sorted(global_fields_loaded)
                self._cache.set_global_product(product_id, global_payload)

        product_data = {
            key: value
            for key, value in global_payload.items()
            if key != "_api_fields_loaded"
        }
        product_data.update(
            {
                key: value
                for key, value in country_payload.items()
                if key != "_api_fields_loaded"
            }
        )
        product_data["product_id"] = str(product_id)
        product_data["_loaded_api_fields"] = sorted(current_fields)

        return await self._attach_shipping_fee(
            product_data=product_data,
            product_id=product_id,
            country=cc,
            ctx=ctx,
            error_collector=error_collector,
            fetch_shipping_fee=fetch_shipping_fee,
        )

    async def _attach_shipping_fee(
        self,
        *,
        product_data: Dict[str, Any],
        product_id: str,
        country: str,
        ctx: EffectiveMarketerContext,
        error_collector: Optional[ApiErrorCollector] = None,
        fetch_shipping_fee: bool = True,
    ) -> Dict[str, Any]:
        """Attach a country-specific fee while keeping the public product contract unchanged."""
        if not fetch_shipping_fee:
            product_data["shipping_fees"] = "N/A"
            return product_data

        cc = (country or "DZ").strip().upper()
        currency = currency_for_country(cc)
        shipping_params = product_data.get("_shipping_params")
        if not isinstance(shipping_params, dict):
            product_data["shipping_fees"] = "N/A"
            return product_data

        sku_id = str(shipping_params.get("sku_id") or "")
        if not sku_id:
            product_data["shipping_fees"] = "N/A"
            return product_data

        cached_fee = self._cache.get_shipping_fee(
            product_id=product_id,
            sku_id=sku_id,
            country=cc,
            currency=currency,
        )
        if cached_fee is not None:
            product_data["shipping_fees"] = cached_fee
            return product_data

        on_api_error, on_tracking_success = self._api_callbacks(
            ctx, error_collector
        )
        fee = await self._api.get_product_shipping_fee(
            product_id=product_id,
            sku_id=sku_id,
            target_sale_price=str(shipping_params.get("target_sale_price") or ""),
            tax_rate=str(shipping_params.get("tax_rate") or ""),
            app_key=ctx.app_key,
            app_secret=ctx.app_secret,
            tracking_id=ctx.tracking_id,
            country=cc,
            currency=currency,
            on_api_error=on_api_error,
            on_tracking_success=on_tracking_success,
        )
        formatted_fee = _format_shipping_fee(fee, currency)
        product_data["shipping_fees"] = formatted_fee
        if (
            fee is not None
            and formatted_fee != "N/A"
            and not self._has_tracking_id_error(ctx)
        ):
            self._cache.set_shipping_fee(
                product_id=product_id,
                sku_id=sku_id,
                country=cc,
                currency=currency,
                shipping_fee=formatted_fee,
            )
        return product_data

    async def get_eight_affiliate_offers_with_cache(
        self,
        *,
        product_id: str,
        ctx: EffectiveMarketerContext,
        error_collector: Optional[ApiErrorCollector] = None,
        requested_offer_keys: Optional[set[str]] = None,
    ) -> list:
        tracking_error_pending = self._has_tracking_id_error(ctx)
        requested_keys = (
            list(OFFER_KEYS)
            if requested_offer_keys is None
            else [key for key in OFFER_KEYS if key in requested_offer_keys]
        )
        if not requested_keys:
            if not tracking_error_pending:
                cached = self._cache.get_affiliate_offers(
                    product_id=product_id,
                    modirateur_id=ctx.effective_modirateur_id,
                    interface=ctx.interface,
                    tracking_id=ctx.tracking_id,
                )
                if cached is not None:
                    return cached
            return []

        cached_offers: list[Dict[str, Any]] = []
        if not tracking_error_pending:
            cached = self._cache.get_affiliate_offers(
                product_id=product_id,
                modirateur_id=ctx.effective_modirateur_id,
                interface=ctx.interface,
                tracking_id=ctx.tracking_id,
            )
            if cached is not None:
                cached_by_key = {
                    item.get("key"): item
                    for item in cached
                    if item.get("key")
                }
                cached_offers = [
                    cached_by_key[key]
                    for key in requested_keys
                    if key in cached_by_key
                ]
                missing_keys = [
                    key for key in requested_keys if key not in cached_by_key
                ]
                if not missing_keys:
                    return cached
            else:
                missing_keys = requested_keys
        else:
            missing_keys = requested_keys

        on_api_error, on_tracking_success = self._api_callbacks(
            ctx, error_collector
        )
        offers = await self._api.generate_eight_offers(
            product_id=product_id,
            app_key=ctx.app_key,
            app_secret=ctx.app_secret,
            tracking_id=ctx.tracking_id,
            offer_keys=missing_keys,
            on_api_error=on_api_error,
            on_tracking_success=on_tracking_success,
        )
        if not self._has_tracking_id_error(ctx):
            self._cache.set_affiliate_offers(
                product_id=product_id,
                modirateur_id=ctx.effective_modirateur_id,
                interface=ctx.interface,
                tracking_id=ctx.tracking_id,
                offers=offers,
            )
            cached_after_fetch = self._cache.get_affiliate_offers(
                product_id=product_id,
                modirateur_id=ctx.effective_modirateur_id,
                interface=ctx.interface,
                tracking_id=ctx.tracking_id,
            )
            if cached_after_fetch is not None:
                return cached_after_fetch
        offers_by_key = {
            item.get("key"): item
            for item in [*cached_offers, *offers]
            if item.get("key")
        }
        return [offers_by_key[key] for key in requested_keys if key in offers_by_key]

    async def get_single_affiliate_link_with_cache(
        self,
        *,
        source_url: str,
        ctx: EffectiveMarketerContext,
        error_collector: Optional[ApiErrorCollector] = None,
    ) -> str:
        if not source_url or source_url == "N/A":
            return source_url
        tracking_error_pending = self._has_tracking_id_error(ctx)
        if not tracking_error_pending:
            cached = self._cache.get_single_affiliate_link(
                source_url=source_url,
                modirateur_id=ctx.effective_modirateur_id,
                interface=ctx.interface,
                tracking_id=ctx.tracking_id,
            )
            if cached:
                return cached
        on_api_error, on_tracking_success = self._api_callbacks(
            ctx, error_collector
        )
        generated = await self._api.generate_single_affiliate_link(
            source_url=source_url,
            app_key=ctx.app_key,
            app_secret=ctx.app_secret,
            tracking_id=ctx.tracking_id,
            on_api_error=on_api_error,
            on_tracking_success=on_tracking_success,
        )
        if generated and not self._has_tracking_id_error(ctx):
            self._cache.set_single_affiliate_link(
                source_url=source_url,
                modirateur_id=ctx.effective_modirateur_id,
                interface=ctx.interface,
                tracking_id=ctx.tracking_id,
                promotion_link=generated,
            )
            return generated
        return source_url

    async def process_product_url(
        self,
        *,
        raw_url: str,
        modirateur_id: str,
        interface: Literal["bot", "app"],
        user_identity: str,
        message_template: Optional[str] = None,
        country: str = "DZ",
        language: str = "ar",
        user_name: str = "",
        count_request: bool = True,
    ) -> Dict[str, Any]:
        """End-to-end product link processing shared by Telegram bot and Expo app."""
        product_id, canonical_url = await resolve_product_id_and_url(
            raw_url, cache=self._cache
        )
        if not product_id:
            raise InvalidAliExpressUrlError("Unsupported or invalid AliExpress product link")

        # Resolve effective marketer configuration independently for 'bot' vs 'app'
        ctx = await self._resolver.resolve(modirateur_id, interface=interface)

        # Increment valid request counters on ORIGINAL modirateur_id (Section 5 & 21)
        if count_request and user_identity:
            try:
                if interface == "bot":
                    await self._repo.increment_bot_user_requests(
                        modirateur_id=ctx.original_modirateur_id,
                        user_id=user_identity,
                        user_name=user_name,
                        language=language,
                        country=country,
                    )
                else:
                    await self._repo.increment_app_user_requests(
                        modirateur_id=ctx.original_modirateur_id,
                        android_id=user_identity,
                        user_name=user_name,
                        language=language,
                        country=country,
                    )
            except Exception as exc:
                logger.error("Failed to increment request counter: %s", exc)

        # Fetch product data, affiliate offers, and this effective marketer's country coupons.
        error_collector = ApiErrorCollector()
        template_requirements: Optional[ProductTemplateRequirements] = None
        requested_api_fields: Optional[set[str]] = None
        requested_offer_keys: Optional[set[str]] = None
        fetch_shipping_fee = True
        if interface == "bot" and message_template is not None:
            template_requirements = product_template_requirements(
                message_template,
                include_product_image=True,
            )
            requested_api_fields = set(template_requirements.api_fields)
            requested_offer_keys = set(template_requirements.offer_keys)
            fetch_shipping_fee = template_requirements.needs_shipping_fee

        product_data, offers, coupon_rows = await asyncio.gather(
            self.get_product_data_with_cache(
                product_id=product_id,
                country=country,
                ctx=ctx,
                language=language,
                error_collector=error_collector,
                requested_api_fields=requested_api_fields,
                fetch_shipping_fee=fetch_shipping_fee,
            ),
            self.get_eight_affiliate_offers_with_cache(
                product_id=product_id,
                ctx=ctx,
                error_collector=error_collector,
                requested_offer_keys=requested_offer_keys,
            ),
            self._repo.list_coupons_for_marketer_and_country(
                ctx.effective_modirateur_id,
                country,
            ),
        )

        buy_now_url = (
            await self.get_single_affiliate_link_with_cache(
                source_url=canonical_url,
                ctx=ctx,
                error_collector=error_collector,
            )
            if template_requirements and template_requirements.needs_product_link
            else None
        )

        # Affiliate store link (cached per marketer+interface)
        shop_url = product_data.get("shop_url") or "N/A"
        needs_affiliate_store_link = (
            template_requirements is None
            or "shop_url" in template_requirements.api_fields
        )
        affiliate_store_url = (
            await self.get_single_affiliate_link_with_cache(
                source_url=shop_url,
                ctx=ctx,
                error_collector=error_collector,
            )
            if (
                needs_affiliate_store_link
                and shop_url
                and shop_url != "N/A"
                and "/store/" in shop_url
            )
            else shop_url
        )
        await self.finalize_tracking_error_state(ctx, error_collector)

        # Authoritative coupon selection (offresupdate algorithm) — NO Seller_coupon here!
        display_price = product_data.get("price") or "N/A"
        price_num = parse_numeric_price(display_price)
        # Coupon amounts and thresholds remain exactly as stored; country currency does not convert them.
        best_coupon = find_best_coupon_with_code_fallback(coupon_rows, price_num)
        final_price = add_shipping_fee_to_final_price(
            calculate_final_price(display_price, best_coupon, seller_coupon=None),
            product_data.get("shipping_fees"),
        )

        summary_parts = []
        for row in coupon_rows:
            val_str = row.get("code_value")
            codes = get_coupon_codes(row)
            if val_str and codes:
                summary_parts.append(f"{val_str} => {', '.join(codes)}")

        promo_codes = best_coupon.codes if best_coupon else []

        response = {
            "product_id": product_id,
            "canonical_url": canonical_url,
            "original_modirateur_id": ctx.original_modirateur_id,
            "effective_modirateur_id": ctx.effective_modirateur_id,
            "interface": interface,
            "country": (country or "DZ").strip().upper(),
            "language": (language or "ar").strip().lower(),
            "title": product_data.get("title") or "AliExpress Product",
            "image_url": product_data.get("image_url"),
            "price": display_price,
            "original_price": product_data.get("original_price") or "N/A",
            "final_price": final_price,
            "discount": product_data.get("discount") or "0%",
            "store_name": product_data.get("store_name") or "Unknown Store",
            "evaluate_rate": product_data.get("evaluate_rate") or "N/A",
            "shop_url": shop_url,
            "affiliate_store_url": affiliate_store_url,
            "category_name": product_data.get("category_name") or "N/A",
            # Template contract: category_name is main; first_level_category_name is subcategory.
            "first_level_category_name": product_data.get("second_category_name") or "N/A",
            "second_level_category_name": product_data.get("second_category_name") or "N/A",
            "commission_rate": product_data.get("commission_rate") or "0%",
            "orders": product_data.get("orders") or "N/A",
            "shipping_fees": product_data.get("shipping_fees") or "N/A",
            "coupon_value": best_coupon.format_value() if best_coupon else "",
            "coupon_raw_value": best_coupon.raw_value if best_coupon else "",
            "promo_codes": promo_codes,
            "coupons_summary": "\n".join(summary_parts),
            "offers": offers,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
        if (
            interface == "bot"
            and "commission_cashback" in template_placeholders(message_template)
        ):
            response["commission_cashback"] = calculate_commission_cashback(
                display_price,
                product_data.get("commission_rate"),
                ctx.marketer.get("cashback_rate"),
            )
        if template_requirements is not None:
            response["buy_now_url"] = buy_now_url
            response["link_offer"] = buy_now_url
            response["_loaded_api_fields"] = product_data.get(
                "_loaded_api_fields",
                [],
            )
            response["_loaded_offer_keys"] = [
                item["key"] for item in offers if item.get("key")
            ]
            response["_shipping_fee_loaded"] = fetch_shipping_fee
            response["_loaded_product_link"] = bool(
                template_requirements.needs_product_link
            )
            response["_loaded_affiliate_store_link"] = needs_affiliate_store_link
        return response
