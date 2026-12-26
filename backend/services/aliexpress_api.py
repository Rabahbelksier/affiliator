"""Shared async AliExpress Affiliate Open Platform API client.

Enforces:
- HMAC-SHA256 signing matching both reference repositories.
- target_language is ALWAYS 'EN' for product details (Section 8).
- Tier 1 (country-specific) + Tier 2 (global catalog, price-neutral fields only).
- 8 affiliate offer links matching offresupdate & Rabah_coupons_bot_v3 with primary + secondary fallback.
- Rate-limit (ApiCallLimit) retry handling & connection pooling via httpx.AsyncClient.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence

import httpx

from backend.config import ALIEXPRESS_API_URL
from backend.services.coupons import parse_numeric_price

logger = logging.getLogger("backend.services.aliexpress_api")

ApiErrorCallback = Callable[[str], Awaitable[None]]
TrackingSuccessCallback = Callable[[], Awaitable[None]]
TRACKING_ID_ERROR = "TrackingId input parameter error"
SUCCESS_RESPONSE_CODES = {"0", "200"}
SUCCESS_RESPONSE_MESSAGES = {"ok", "success", "call succeeds"}


def _extract_api_error(data: Any) -> Optional[tuple[str, str]]:
    """Read both TOP error_response and AliExpress method resp_result errors."""
    if not isinstance(data, dict):
        return None

    error_response = data.get("error_response")
    if isinstance(error_response, dict):
        code = str(error_response.get("code") or "").strip()
        message = str(
            error_response.get("msg") or code or "Unknown AliExpress API error"
        ).strip()
        return code, message

    for response_name, response_payload in data.items():
        if not str(response_name).endswith("_response"):
            continue
        if not isinstance(response_payload, dict):
            continue
        result = response_payload.get("resp_result")
        if not isinstance(result, dict):
            continue

        code = str(result.get("resp_code") or "").strip()
        message = str(result.get("resp_msg") or "").strip()
        if TRACKING_ID_ERROR.casefold() in message.casefold():
            return code, message

        code_is_success = code.casefold() in SUCCESS_RESPONSE_CODES
        message_is_success = message.casefold() in SUCCESS_RESPONSE_MESSAGES
        if (code and not code_is_success) or (message and not message_is_success):
            return code, message or code or "Unknown AliExpress API error"

    return None

PRICE_NEUTRAL_FIELDS = (
    "title",
    "image_url",
    "store_name",
    "evaluate_rate",
    "shop_url",
    "category_name",
    "second_category_name",
    "commission_rate",
    "orders",
)

PRODUCT_DETAIL_FIELDS = (
    "commission_rate,sale_price,app_sale_price,original_price,"
    "product_main_image_url,product_title,evaluate_rate,lastest_volume,"
    "shop_url,shop_name,first_level_category_name,second_level_category_name,"
    "discount,target_sale_price,target_original_price,product_detail_url,"
    "product_small_image_urls,product_id,target_sale_price_currency,"
    "target_original_price_currency,ship_to_days,sku_id,tax_rate"
)


def generate_api_signature(params: Dict[str, str], app_secret: str) -> str:
    """Compute AliExpress TOP HMAC-SHA256 signature."""
    param_string = "".join(f"{k}{v}" for k, v in sorted(params.items()))
    return (
        hmac.new(
            app_secret.encode("utf-8"),
            param_string.encode("utf-8"),
            hashlib.sha256,
        )
        .hexdigest()
        .upper()
    )


def build_eight_offer_definitions(product_id: str) -> List[Dict[str, str]]:
    """Return the exact 8 affiliate offer definitions from offresupdate & Rabah_coupons_bot_v3."""
    return [
        {
            "key": "coin_link",
            "name_ar": "العرض في صفحة العملات",
            "name_en": "Coin Page Offer",
            "primary_url": f"https://m.aliexpress.com/p/coin-index/index.html?_immersiveMode=true&productIds={product_id}",
            "secondary_url": f"https://m.aliexpress.com/p/coin-index/index.html?_immersiveMode=true&tabname=configTab_1926001&productIds={product_id}",
        },
        {
            "key": "direct_link",
            "name_ar": "رابط مباشر للمنتج",
            "name_en": "Direct Product Link",
            "primary_url": f"https://www.aliexpress.com/item/{product_id}.html?sourceType=620",
            "secondary_url": f"https://star.aliexpress.com/share/share.htm?redirectUrl=https://www.aliexpress.com/item/{product_id}.html?sourceType=620",
        },
        {
            "key": "super_link",
            "name_ar": "عرض السوبر ديلز",
            "name_en": "Super Deals",
            "primary_url": f"https://www.aliexpress.com/item/{product_id}.html?sourceType=562",
            "secondary_url": f"https://star.aliexpress.com/share/share.htm?redirectUrl=https://www.aliexpress.com/item/{product_id}.html?sourceType=562",
        },
        {
            "key": "big_save_link",
            "name_ar": "عرض البيق سايف",
            "name_en": "Big Save Discount",
            "primary_url": f"https://www.aliexpress.com/item/{product_id}.html?sourceType=680",
            "secondary_url": f"https://star.aliexpress.com/share/share.htm?redirectUrl=https://www.aliexpress.com/item/{product_id}.html?sourceType=680",
        },
        {
            "key": "limited_link",
            "name_ar": "العرض المحدود",
            "name_en": "Limited Discount",
            "primary_url": f"https://www.aliexpress.com/item/{product_id}.html?sourceType=561",
            "secondary_url": f"https://star.aliexpress.com/share/share.htm?redirectUrl=https://www.aliexpress.com/item/{product_id}.html?sourceType=561",
        },
        {
            "key": "potential_link",
            "name_ar": "خصم محتمل",
            "name_en": "Potential Discount",
            "primary_url": f"https://www.aliexpress.com/item/{product_id}.html?sourceType=504",
            "secondary_url": f"https://star.aliexpress.com/share/share.htm?redirectUrl=https://www.aliexpress.com/item/{product_id}.html?sourceType=504",
        },
        {
            "key": "bundle_direct_link",
            "name_ar": "عرض الباندل",
            "name_en": "Bundle Direct",
            "primary_url": f"https://www.aliexpress.com/item/{product_id}.html?sourceType=570",
            "secondary_url": f"https://star.aliexpress.com/share/share.htm?redirectUrl=https://www.aliexpress.com/item/{product_id}.html?sourceType=570",
        },
        {
            "key": "bundle_page_link",
            "name_ar": "العرض في صفحة الباندل",
            "name_en": "Bundle Deals Page",
            "primary_url": f"https://www.aliexpress.com/ssr/300000512/BundleDeals2?&pha_manifest=ssr&productIds={product_id}",
            "secondary_url": f"https://star.aliexpress.com/share/share.htm?redirectUrl=https://www.aliexpress.com/ssr/300000512/BundleDeals2?&pha_manifest=ssr&productIds={product_id}",
        },
    ]


def _normalize_shop_url(shop_url: str) -> str:
    if not shop_url or shop_url == "N/A":
        return "N/A"
    if "/store/" in shop_url:
        try:
            store_id = shop_url.split("/store/")[1].split("/")[0].split("?")[0]
            if store_id:
                return f"https://m.aliexpress.com/store/{store_id}?shopId={store_id}"
        except Exception:
            pass
    return shop_url


class AliExpressApiClient:
    """Async AliExpress Affiliate API client with persistent keep-alive pool."""

    def __init__(self, http_client: Optional[httpx.AsyncClient] = None) -> None:
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(8.0, connect=4.0),
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=50),
        )
        self._link_semaphore = asyncio.Semaphore(8)

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _post_signed(
        self,
        method: str,
        extra_params: Dict[str, str],
        app_key: str,
        app_secret: str,
        max_retries: int = 3,
        *,
        on_api_error: Optional[ApiErrorCallback] = None,
        on_tracking_success: Optional[TrackingSuccessCallback] = None,
        retry_tracking_id_error: bool = False,
    ) -> Optional[Dict[str, Any]]:
        if not app_key or not app_secret:
            logger.warning("AliExpress API credentials missing for method=%s", method)
            return None

        for attempt in range(max_retries):
            params: Dict[str, str] = {
                "method": method,
                "app_key": app_key,
                "sign_method": "sha256",
                "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                "format": "json",
                "v": "2.0",
            }
            params.update(extra_params)
            params["sign"] = generate_api_signature(params, app_secret)

            try:
                resp = await self._client.post(
                    ALIEXPRESS_API_URL,
                    data=params,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                if resp.status_code != 200:
                    logger.warning(
                        "AliExpress API HTTP %d on %s (attempt %d/%d)",
                        resp.status_code,
                        method,
                        attempt + 1,
                        max_retries,
                    )
                    if attempt < max_retries - 1:
                        await asyncio.sleep(0.5 * (attempt + 1))
                        continue
                    return None

                data = resp.json()
                api_error = _extract_api_error(data)
                if api_error:
                    code, msg = api_error
                    logger.warning(
                        "AliExpress API error on %s (attempt %d/%d): [%s] %s",
                        method,
                        attempt + 1,
                        max_retries,
                        code,
                        msg,
                    )
                    if on_api_error:
                        try:
                            await on_api_error(msg.replace("\r", " ").replace("\n", " ").strip())
                        except Exception:
                            logger.exception(
                                "Could not persist AliExpress API error for method=%s",
                                method,
                            )
                    if (
                        retry_tracking_id_error
                        and TRACKING_ID_ERROR.casefold() in msg.casefold()
                        and str(extra_params.get("tracking_id") or "").strip().casefold()
                        != "default"
                    ):
                        retry_params = dict(extra_params)
                        retry_params["tracking_id"] = "default"
                        return await self._post_signed(
                            method,
                            retry_params,
                            app_key,
                            app_secret,
                            max_retries=1,
                            on_api_error=on_api_error,
                        )
                    if code == "ApiCallLimit" and attempt < max_retries - 1:
                        wait = 5.5 if "5 seconds" in msg else 1.5 * (attempt + 1)
                        await asyncio.sleep(wait)
                        continue
                    return None
                if on_tracking_success:
                    try:
                        await on_tracking_success()
                    except Exception:
                        logger.exception(
                            "Could not clear resolved AliExpress tracking error for method=%s",
                            method,
                        )
                return data
            except (httpx.TimeoutException, httpx.HTTPError) as exc:
                logger.warning(
                    "AliExpress API transport error on %s (attempt %d/%d): %s",
                    method,
                    attempt + 1,
                    max_retries,
                    exc,
                )
                if attempt < max_retries - 1:
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                return None
            except Exception as exc:
                logger.error("Unexpected AliExpress API error on %s: %s", method, exc)
                return None
        return None

    async def get_product_details(
        self,
        product_id: str,
        app_key: str,
        app_secret: str,
        tracking_id: str,
        country: Optional[str] = "DZ",
        currency: str = "USD",
        *,
        fields: Optional[Sequence[str]] = None,
        on_api_error: Optional[ApiErrorCallback] = None,
        on_tracking_success: Optional[TrackingSuccessCallback] = None,
    ) -> Optional[Dict[str, Any]]:
        """Call aliexpress.affiliate.productdetail.get with target_language ALWAYS set to 'EN'."""
        requested_fields = (
            ",".join(dict.fromkeys(field.strip() for field in fields if field.strip()))
            if fields is not None
            else PRODUCT_DETAIL_FIELDS
        )
        if not requested_fields:
            return None
        extra: Dict[str, str] = {
            "product_ids": str(product_id),
            "target_currency": currency,
            "target_language": "EN",  # Mandatory Section 8 rule
            "tracking_id": tracking_id,
            "fields": requested_fields,
        }
        if country and country.strip():
            extra["country"] = country.strip().upper()

        data = await self._post_signed(
            "aliexpress.affiliate.productdetail.get",
            extra,
            app_key,
            app_secret,
            on_api_error=on_api_error,
            on_tracking_success=on_tracking_success,
            retry_tracking_id_error=True,
        )
        if not data:
            return None

        products = (
            data.get("aliexpress_affiliate_productdetail_get_response", {})
            .get("resp_result", {})
            .get("result", {})
            .get("products", {})
            .get("product")
        )
        if not products:
            return None

        p = products[0] if isinstance(products, list) else products
        if not isinstance(p, dict):
            return None

        sale_price = p.get("target_sale_price") or p.get("app_sale_price") or "N/A"
        original_price = p.get("target_original_price") or p.get("original_price") or "N/A"
        discount = p.get("target_discount") or p.get("discount") or ""
        price_currency = p.get("target_sale_price_currency") or currency
        original_currency = p.get("target_original_price_currency") or currency

        if not discount and sale_price != "N/A" and original_price != "N/A":
            try:
                orig_num = parse_numeric_price(original_price)
                sale_num = parse_numeric_price(sale_price)
                if orig_num and sale_num is not None and orig_num > 0 and sale_num >= 0:
                    discount = f"{((orig_num - sale_num) / orig_num) * 100:.1f}%"
            except Exception:
                discount = ""

        image_url = p.get("product_main_image_url") or p.get("first_image_url") or None
        if image_url and isinstance(image_url, str) and image_url.startswith("//"):
            image_url = f"https:{image_url}"

        price_str = f"{sale_price} {price_currency}" if sale_price != "N/A" else "N/A"
        orig_str = f"{original_price} {original_currency}" if original_price != "N/A" else "N/A"

        return {
            "product_id": str(product_id),
            "title": (p.get("product_title") or "").strip(),
            "image_url": image_url,
            "price": price_str,
            "original_price": orig_str,
            "discount": str(discount or "0%"),
            "store_name": p.get("shop_name") or "Unknown Store",
            "evaluate_rate": str(p.get("evaluate_rate") or "N/A"),
            "shop_url": _normalize_shop_url(p.get("shop_url") or "N/A"),
            "category_name": p.get("first_level_category_name") or "N/A",
            "second_category_name": p.get("second_level_category_name") or "N/A",
            "commission_rate": str(p.get("commission_rate") or "0%"),
            "orders": str(p.get("lastest_volume") or "N/A"),
            "_shipping_params": {
                "sku_id": str(p.get("sku_id") or ""),
                "target_sale_price": str(
                    p.get("target_sale_price") or p.get("app_sale_price") or ""
                ),
                "tax_rate": str(p.get("tax_rate") or ""),
            },
            "raw_api_product": p,
        }

    async def get_product_shipping_fee(
        self,
        *,
        product_id: str,
        sku_id: str,
        target_sale_price: str,
        tax_rate: str,
        app_key: str,
        app_secret: str,
        tracking_id: str,
        country: str,
        currency: str,
        on_api_error: Optional[ApiErrorCallback] = None,
        on_tracking_success: Optional[TrackingSuccessCallback] = None,
    ) -> Optional[str]:
        """Fetch only the shipping fee for a product SKU and destination."""
        destination = (country or "").strip().upper()
        if not all(
            (
                product_id,
                sku_id,
                target_sale_price,
                tax_rate,
                tracking_id,
                destination,
                currency,
            )
        ):
            logger.debug(
                "Skipping AliExpress shipping lookup because required product or destination data is missing"
            )
            return None

        data = await self._post_signed(
            "aliexpress.affiliate.product.shipping.get",
            {
                "product_id": str(product_id),
                "sku_id": str(sku_id),
                "target_sale_price": str(target_sale_price),
                "tax_rate": str(tax_rate),
                "target_currency": str(currency),
                "target_language": "EN",
                "tracking_id": tracking_id,
                "ship_to_country": destination,
                "fields": "shipping_fee",
            },
            app_key,
            app_secret,
            on_api_error=on_api_error,
            on_tracking_success=on_tracking_success,
            retry_tracking_id_error=True,
        )
        if not data:
            return None

        result = (
            data.get("aliexpress_affiliate_product_shipping_get_response", {})
            .get("resp_result", {})
            .get("result", {})
        )
        fee = result.get("shipping_fee") if isinstance(result, dict) else None
        if fee is None:
            return None
        fee_value = str(fee).strip()
        return fee_value or None

    async def generate_single_affiliate_link(
        self,
        source_url: str,
        app_key: str,
        app_secret: str,
        tracking_id: str,
        *,
        on_api_error: Optional[ApiErrorCallback] = None,
        on_tracking_success: Optional[TrackingSuccessCallback] = None,
    ) -> Optional[str]:
        """Call aliexpress.affiliate.link.generate for one URL."""
        if not source_url or not tracking_id:
            return None
        async with self._link_semaphore:
            data = await self._post_signed(
                "aliexpress.affiliate.link.generate",
                {
                    "tracking_id": tracking_id,
                    "promotion_link_type": "0",
                    "source_values": source_url,
                },
                app_key,
                app_secret,
                max_retries=2,
                on_api_error=on_api_error,
                on_tracking_success=on_tracking_success,
                retry_tracking_id_error=True,
            )
        if not data:
            return None

        promo_links = (
            data.get("aliexpress_affiliate_link_generate_response", {})
            .get("resp_result", {})
            .get("result", {})
            .get("promotion_links", {})
            .get("promotion_link")
        )
        if isinstance(promo_links, list) and promo_links:
            return promo_links[0].get("promotion_link")
        if isinstance(promo_links, dict):
            return promo_links.get("promotion_link")
        return None

    async def generate_eight_offers(
        self,
        product_id: str,
        app_key: str,
        app_secret: str,
        tracking_id: str,
        *,
        offer_keys: Optional[Sequence[str]] = None,
        on_api_error: Optional[ApiErrorCallback] = None,
        on_tracking_success: Optional[TrackingSuccessCallback] = None,
    ) -> List[Dict[str, Any]]:
        """Generate all 8 affiliate offer links in parallel with secondary fallback."""
        definitions = build_eight_offer_definitions(product_id)
        if offer_keys is not None:
            requested_keys = set(offer_keys)
            definitions = [item for item in definitions if item["key"] in requested_keys]
        if not definitions:
            return []

        primary_results = await asyncio.gather(
            *(
                self.generate_single_affiliate_link(
                    d["primary_url"], app_key, app_secret, tracking_id,
                    on_api_error=on_api_error,
                    on_tracking_success=on_tracking_success,
                )
                for d in definitions
            )
        )

        # Retry failed items with their secondary star.aliexpress.com wrapper URL
        secondary_tasks = [
            self.generate_single_affiliate_link(
                d["secondary_url"], app_key, app_secret, tracking_id,
                on_api_error=on_api_error,
                on_tracking_success=on_tracking_success,
            )
            if not primary_results[idx]
            else asyncio.sleep(0, result=None)
            for idx, d in enumerate(definitions)
        ]
        secondary_results = await asyncio.gather(*secondary_tasks)

        results: List[Dict[str, Any]] = []
        for idx, d in enumerate(definitions):
            link = primary_results[idx] or secondary_results[idx] or d["primary_url"]
            results.append({
                "key": d["key"],
                "name_ar": d["name_ar"],
                "name_en": d["name_en"],
                "link": link,
                "success": bool(primary_results[idx] or secondary_results[idx]),
            })
        return results
