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
    PRICE_NEUTRAL_FIELDS,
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
from backend.services.scraper import ExternalScraperService
from backend.services.subscription import EffectiveMarketerContext, SubscriptionResolver
from backend.services.url_parser import resolve_product_id_and_url

logger = logging.getLogger("backend.services.product_service")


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
    ) -> Dict[str, Any]:
        """Retrieve product details reusing global cache and separate country price cache."""
        cc = (country or "DZ").strip().upper()
        global_cached = self._cache.get_global_product(product_id)
        country_price_cached = self._cache.get_country_price(product_id, cc)
        if self._has_tracking_id_error(ctx):
            # A product cached through the "default" tracking retry must not
            # hide a later successful request using the marketer's own ID.
            global_cached = None
            country_price_cached = None

        on_api_error, on_tracking_success = self._api_callbacks(
            ctx, error_collector
        )

        if (
            global_cached
            and country_price_cached
            and "_shipping_params" in country_price_cached
        ):
            merged = dict(global_cached)
            merged.update(country_price_cached)
            return await self._attach_shipping_fee(
                product_data=merged,
                product_id=product_id,
                country=cc,
                ctx=ctx,
                error_collector=error_collector,
            )

        # Need API lookup (either global info missing or country price missing)
        tier1 = await self._api.get_product_details(
            product_id=product_id,
            app_key=ctx.app_key,
            app_secret=ctx.app_secret,
            tracking_id=ctx.tracking_id,
            country=cc,
            currency=currency_for_country(cc),
            on_api_error=on_api_error,
            on_tracking_success=on_tracking_success,
        )

        if tier1:
            # Store price-neutral info globally (preserve existing global entry if already complete)
            global_payload = {k: tier1.get(k) for k in PRICE_NEUTRAL_FIELDS}
            global_payload["product_id"] = str(product_id)
            tracking_error_pending = self._has_tracking_id_error(ctx)
            if not tracking_error_pending and (
                not global_cached or not global_cached.get("title")
            ):
                self._cache.set_global_product(product_id, global_payload)

            # Store country-specific price separately (never destroys other countries or global cache)
            price_payload = {
                "price": tier1.get("price", "N/A"),
                "original_price": tier1.get("original_price", "N/A"),
                "discount": tier1.get("discount", "0%"),
                "country": cc,
                "_shipping_params": tier1.get("_shipping_params"),
            }
            if not tracking_error_pending:
                self._cache.set_country_price(product_id, cc, price_payload)

            merged = dict(global_cached or global_payload)
            merged.update(price_payload)
            return await self._attach_shipping_fee(
                product_data=merged,
                product_id=product_id,
                country=cc,
                ctx=ctx,
                error_collector=error_collector,
            )

        # Tier 1 failed -> reuse global_cached if available, otherwise Tier 2 global catalog lookup
        base_data: Dict[str, Any] = dict(global_cached) if global_cached else {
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
            "shipping_fees": "N/A",
        }

        if not global_cached:
            tier2 = await self._api.get_product_details(
                product_id=product_id,
                app_key=ctx.app_key,
                app_secret=ctx.app_secret,
                tracking_id=ctx.tracking_id,
                country="",  # Global catalog lookup
                currency=currency_for_country(cc),
                on_api_error=on_api_error,
                on_tracking_success=on_tracking_success,
            )
            if tier2:
                for field in PRICE_NEUTRAL_FIELDS:
                    if tier2.get(field):
                        base_data[field] = tier2[field]
                base_data["_shipping_params"] = tier2.get("_shipping_params")
                if not self._has_tracking_id_error(ctx):
                    self._cache.set_global_product(product_id, base_data)

        # External scraping API fallback ONLY if title or image is missing (Section 8.1)
        if not base_data.get("title") or not base_data.get("image_url"):
            scraped = await self._scraper.scrape_title_and_image(product_id, lang=language)
            if not base_data.get("title") and scraped.get("title"):
                base_data["title"] = scraped["title"]
            if not base_data.get("image_url") and scraped.get("image_url"):
                base_data["image_url"] = scraped["image_url"]
            if base_data.get("title") or base_data.get("image_url"):
                self._cache.set_global_product(product_id, base_data)

        # Attach country price fields (or N/A if unavailable for this country)
        if country_price_cached:
            base_data.update(country_price_cached)
        else:
            base_data.setdefault("price", "N/A")
            base_data.setdefault("original_price", "N/A")
            base_data.setdefault("discount", "0%")
            base_data["country"] = cc

        return await self._attach_shipping_fee(
            product_data=base_data,
            product_id=product_id,
            country=cc,
            ctx=ctx,
            error_collector=error_collector,
        )

    async def _attach_shipping_fee(
        self,
        *,
        product_data: Dict[str, Any],
        product_id: str,
        country: str,
        ctx: EffectiveMarketerContext,
        error_collector: Optional[ApiErrorCollector] = None,
    ) -> Dict[str, Any]:
        """Attach a country-specific fee while keeping the public product contract unchanged."""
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
    ) -> list:
        tracking_error_pending = self._has_tracking_id_error(ctx)
        if not tracking_error_pending:
            cached = self._cache.get_affiliate_offers(
                product_id=product_id,
                modirateur_id=ctx.effective_modirateur_id,
                interface=ctx.interface,
                tracking_id=ctx.tracking_id,
            )
            if cached is not None:
                return cached

        on_api_error, on_tracking_success = self._api_callbacks(
            ctx, error_collector
        )
        offers = await self._api.generate_eight_offers(
            product_id=product_id,
            app_key=ctx.app_key,
            app_secret=ctx.app_secret,
            tracking_id=ctx.tracking_id,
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
        return offers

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
        product_data, offers, coupon_rows = await asyncio.gather(
            self.get_product_data_with_cache(
                product_id=product_id,
                country=country,
                ctx=ctx,
                language=language,
                error_collector=error_collector,
            ),
            self.get_eight_affiliate_offers_with_cache(
                product_id=product_id,
                ctx=ctx,
                error_collector=error_collector,
            ),
            self._repo.list_coupons_for_marketer_and_country(
                ctx.effective_modirateur_id,
                country,
            ),
        )

        # Affiliate store link (cached per marketer+interface)
        shop_url = product_data.get("shop_url") or "N/A"
        affiliate_store_url = (
            await self.get_single_affiliate_link_with_cache(
                source_url=shop_url,
                ctx=ctx,
                error_collector=error_collector,
            )
            if shop_url and shop_url != "N/A" and "/store/" in shop_url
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

        return {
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
