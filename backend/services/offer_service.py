"""Centralized Offer Card service for offers_modinateur (Section 14 & Section 17).

Used identically by Telegram Top Offers and the Expo app Home & Offer Details screens:
- Filters by effective marketer (respecting independent subscription fallback) and comma-separated country codes.
- Retrieves individual offers strictly by database "id" (returns OfferNotFoundError when deleted).
- Displays and applies "Seller_coupon" ONLY on Offer Details, never on normal Product Details.
- Uses link_offer as the source for Buy Now affiliate link with effective marketer's tracking ID.
- Formats share/copy text using modirateur.design_text_offer_ar / design_text_offer_en.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Literal, Optional

from backend.db.repositories import PlatformRepository
from backend.services.cache import PlatformCache
from backend.services.coupons import (
    add_shipping_fee_to_final_price,
    calculate_final_price,
    find_best_coupon_with_code_fallback,
    parse_numeric_price,
)
from backend.services.product_service import ApiErrorCollector, ProductService
from backend.services.money import calculate_commission_cashback
from backend.services.subscription import SubscriptionResolver
from backend.services.template_renderer import (
    DEFAULT_OFFER_TEMPLATE_AR,
    DEFAULT_OFFER_TEMPLATE_EN,
    render_template,
)
from backend.services.url_parser import resolve_product_id_and_url

logger = logging.getLogger("backend.services.offer_service")


class OfferNotFoundError(LookupError):
    """Raised when an offer card has been deleted or does not exist."""


class OfferService:
    """Shared service for marketer offer cards in offers_modinateur."""

    def __init__(
        self,
        repo: PlatformRepository,
        subscription_resolver: SubscriptionResolver,
        product_service: ProductService,
        cache: PlatformCache,
    ) -> None:
        self._repo = repo
        self._resolver = subscription_resolver
        self._product_service = product_service
        self._cache = cache

    async def list_offer_cards(
        self,
        *,
        modirateur_id: str,
        interface: Literal["bot", "app"],
        country: str,
    ) -> Dict[str, Any]:
        """List offer cards for the effective marketer filtered by comma-separated country."""
        ctx = await self._resolver.resolve(modirateur_id, interface=interface)
        rows = await self._repo.list_offers_for_marketer(
            ctx.effective_modirateur_id,
            country=country,
            order_by_position=interface == "app",
        )

        # Attach cached product image/discount if already in global cache (non-blocking)
        enriched_cards: List[Dict[str, Any]] = []
        for row in rows:
            link = row.get("link_offer") or ""
            pid = self._cache.get_url_product_id(link) if link else None
            cached_prod = self._cache.get_global_product(pid) if pid else None

            enriched_cards.append({
                "id": row["id"],
                "modirateur_id": row["modirateur_id"],
                "country": row.get("country") or "",
                "title": row.get("title") or (cached_prod.get("title") if cached_prod else ""),
                "current_price": row.get("current_price") or "N/A",
                "final_price": row.get("final_price") or row.get("current_price") or "N/A",
                "seller_coupon": row.get("Seller_coupon") or "",
                "observation": row.get("observation") or "",
                "link_offer": link,
                "image_url": cached_prod.get("image_url") if cached_prod else None,
                "discount": cached_prod.get("discount") if cached_prod else None,
                "orders": cached_prod.get("orders") if cached_prod else None,
                "evaluate_rate": cached_prod.get("evaluate_rate") if cached_prod else None,
            })

        return {
            "original_modirateur_id": ctx.original_modirateur_id,
            "effective_modirateur_id": ctx.effective_modirateur_id,
            "is_fallback": ctx.is_fallback,
            "country": (country or "DZ").strip().upper(),
            "offers": enriched_cards,
        }

    async def list_offer_ids(
        self,
        *,
        modirateur_id: str,
        interface: Literal["bot", "app"],
        country: str,
    ) -> List[int]:
        """List only eligible offer IDs for efficient sequential bot pagination."""
        ctx = await self._resolver.resolve(modirateur_id, interface=interface)
        return await self._repo.list_offer_ids_for_marketer(
            ctx.effective_modirateur_id,
            country,
        )

    async def get_offer_details_by_id(
        self,
        *,
        offer_id: int,
        modirateur_id: str,
        interface: Literal["bot", "app"],
        user_identity: str,
        country: str = "DZ",
        language: str = "ar",
        user_name: str = "",
        count_request: bool = True,
    ) -> Dict[str, Any]:
        """Retrieve a single offer by database ID, enrich from AliExpress API & coupons, and generate Buy Now link."""
        ctx = await self._resolver.resolve(modirateur_id, interface=interface)

        offer_row = await self._repo.get_offer_by_id(
            offer_id,
            modirateur_id=ctx.effective_modirateur_id,
        )
        if offer_row is None:
            raise OfferNotFoundError(f"Offer {offer_id} is no longer available")

        # Count valid offer-card retrieval requests (Section 21)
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
                logger.error("Failed to increment request counter on offer %s: %s", offer_id, exc)

        link_offer = (offer_row.get("link_offer") or "").strip()
        product_id, _ = (
            await resolve_product_id_and_url(link_offer, cache=self._cache)
            if link_offer
            else (None, None)
        )

        # Fetch product API info, Buy Now affiliate link, and the effective marketer's country coupons.
        api_error_collector = ApiErrorCollector()
        product_task = (
            self._product_service.get_product_data_with_cache(
                product_id=product_id,
                country=country,
                ctx=ctx,
                language=language,
                error_collector=api_error_collector,
            )
            if product_id
            else asyncio.sleep(0, result={})
        )
        buy_now_task = (
            self._product_service.get_single_affiliate_link_with_cache(
                source_url=link_offer,
                ctx=ctx,
                error_collector=api_error_collector,
            )
            if link_offer
            else asyncio.sleep(0, result="")
        )
        coupons_task = self._repo.list_coupons_for_marketer_and_country(
            ctx.effective_modirateur_id,
            country,
        )

        product_data, buy_now_url, coupon_rows = await asyncio.gather(
            product_task,
            buy_now_task,
            coupons_task,
        )

        shop_url = product_data.get("shop_url") or "N/A"
        affiliate_store_url = (
            await self._product_service.get_single_affiliate_link_with_cache(
                source_url=shop_url,
                ctx=ctx,
                error_collector=api_error_collector,
            )
            if shop_url and shop_url != "N/A" and "/store/" in shop_url
            else shop_url
        )
        await self._product_service.finalize_tracking_error_state(
            ctx,
            api_error_collector,
        )

        # Prefer offer card's stored current_price if present, otherwise API price
        current_price = (
            offer_row.get("current_price")
            or product_data.get("price")
            or "N/A"
        )
        seller_coupon = (offer_row.get("Seller_coupon") or "").strip()
        price_num = parse_numeric_price(current_price)
        best_coupon = find_best_coupon_with_code_fallback(coupon_rows, price_num)
        promo_codes = best_coupon.codes if best_coupon else []

        computed_final = calculate_final_price(
            current_price, best_coupon, seller_coupon=seller_coupon
        )
        final_price = add_shipping_fee_to_final_price(
            (offer_row.get("final_price") or "").strip() or computed_final,
            product_data.get("shipping_fees"),
        )

        title = (offer_row.get("title") or "").strip() or product_data.get("title") or "AliExpress Offer"
        observation = (offer_row.get("observation") or "").strip()

        lang = (language or "ar").strip().lower()
        template_ar = ctx.marketer.get("design_text_offer_ar")
        template_en = ctx.marketer.get("design_text_offer_en")

        template_ctx = {
            "title": title,
            "price": current_price,
            "current_price": current_price,
            "original_price": product_data.get("original_price") or "N/A",
            "final_price": final_price,
            "discount": product_data.get("discount") or "0%",
            "coupon_value": best_coupon.format_value() if best_coupon else "",
            "seller_coupon": seller_coupon,
            "observation": observation,
            "store_name": product_data.get("store_name") or "Unknown Store",
            "evaluate_rate": product_data.get("evaluate_rate") or "N/A",
            "shop_url": shop_url,
            "affiliate_store_url": affiliate_store_url,
            "orders": product_data.get("orders") or "N/A",
            "category_name": product_data.get("category_name") or "N/A",
            "commission_rate": product_data.get("commission_rate") or "0%",
            "shipping_fees": product_data.get("shipping_fees") or "N/A",
            "promo_codes": promo_codes,
            "buy_now_url": buy_now_url or link_offer,
            "link_offer": buy_now_url or link_offer,
            "language": lang,
        }
        if interface == "bot":
            template_ctx["commission_cashback"] = calculate_commission_cashback(
                current_price,
                product_data.get("commission_rate"),
                ctx.marketer.get("cashback_rate"),
            )

        formatted_text_ar = render_template(template_ar, template_ctx, DEFAULT_OFFER_TEMPLATE_AR)
        formatted_text_en = render_template(template_en, template_ctx, DEFAULT_OFFER_TEMPLATE_EN)

        return {
            "id": offer_row["id"],
            "product_id": product_id,
            "original_modirateur_id": ctx.original_modirateur_id,
            "effective_modirateur_id": ctx.effective_modirateur_id,
            "country": (country or "DZ").strip().upper(),
            "offer_countries": offer_row.get("country") or "",
            "title": title,
            "image_url": product_data.get("image_url"),
            "current_price": current_price,
            "original_price": product_data.get("original_price") or "N/A",
            "final_price": final_price,
            "discount": product_data.get("discount") or "0%",
            "seller_coupon": seller_coupon,
            "observation": observation,
            "coupon_value": best_coupon.format_value() if best_coupon else "",
            "coupon_raw_value": best_coupon.raw_value if best_coupon else "",
            "promo_codes": promo_codes,
            "store_name": product_data.get("store_name") or "Unknown Store",
            "evaluate_rate": product_data.get("evaluate_rate") or "N/A",
            "shop_url": shop_url,
            "affiliate_store_url": affiliate_store_url,
            "category_name": product_data.get("category_name") or "N/A",
            "orders": product_data.get("orders") or "N/A",
            "shipping_fees": product_data.get("shipping_fees") or "N/A",
            "buy_now_url": buy_now_url or link_offer,
            "link_offer": link_offer,
            "share_text_ar": formatted_text_ar,
            "share_text_en": formatted_text_en,
            "share_text": formatted_text_ar if lang == "ar" else formatted_text_en,
        }
