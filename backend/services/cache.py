"""Shared multi-layer caching service (no database cache tables).

Enforces Section 10 of the Master Project Specification:
- Global product cache (24h TTL): shared across all marketers and both interfaces by product_id.
- Country-dependent price cache (24h TTL): stored separately per (product_id, country),
  never overwriting or destroying the global product cache.
- Affiliate link cache (24h TTL): strictly isolated by (product_id, modirateur_id, interface, tracking_id).
  Never shared across marketers or across bot/app interfaces with different tracking IDs.
- Scraping cache (24h TTL): caches scraped title & image separately (keyed by product_id + lang).
- Targeted invalidation: marketer config changes invalidate ONLY affected entries immediately
  without flushing unrelated marketers or global product data.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from typing import Any, Dict, Optional

from cachetools import TTLCache

logger = logging.getLogger("backend.services.cache")


def _short_hash(value: str) -> str:
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()[:12]


class PlatformCache:
    """Thread-safe in-memory multi-layer TTL cache with targeted invalidation."""

    def __init__(self, ttl_seconds: int = 86400, max_size: int = 10000) -> None:
        self._ttl = ttl_seconds
        self._lock = threading.RLock()

        # 10.1 Shared product details (key: product_id)
        self._global_products: TTLCache = TTLCache(maxsize=max_size, ttl=ttl_seconds)

        # 10.2 Country-dependent prices (key: (product_id, country))
        self._country_prices: TTLCache = TTLCache(maxsize=max_size * 2, ttl=ttl_seconds)

        # Country- and SKU-dependent shipping fees.
        self._shipping_fees: TTLCache = TTLCache(maxsize=max_size * 4, ttl=ttl_seconds)

        # 10.3 Affiliate links (key: (product_id, modirateur_id, interface, tracking_id_hash))
        self._affiliate_links: TTLCache = TTLCache(maxsize=max_size * 4, ttl=ttl_seconds)

        # Single affiliate link cache (e.g., store URL or offer link_offer)
        # key: (url_hash, modirateur_id, interface, tracking_id_hash)
        self._single_affiliate_links: TTLCache = TTLCache(maxsize=max_size * 4, ttl=ttl_seconds)

        # 10.4 Scraping fallback cache (key: (product_id, lang))
        self._scrape_cache: TTLCache = TTLCache(maxsize=max_size, ttl=ttl_seconds)

        # Short-lived URL -> product_id resolution cache (1h)
        self._url_pid_cache: TTLCache = TTLCache(maxsize=max_size, ttl=3600)

        # Fingerprints of marketer tracking IDs / credentials for immediate invalidation
        self._marketer_fingerprints: Dict[str, Dict[str, str]] = {}

    # ── URL -> Product ID ─────────────────────────────────────────────────────

    def get_url_product_id(self, url: str) -> Optional[str]:
        with self._lock:
            return self._url_pid_cache.get(url)

    def set_url_product_id(self, url: str, product_id: str) -> None:
        with self._lock:
            self._url_pid_cache[url] = product_id

    # ── 10.1 Shared Global Product Cache ──────────────────────────────────────

    def get_global_product(self, product_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            val = self._global_products.get(str(product_id))
            return dict(val) if val is not None else None

    def set_global_product(self, product_id: str, data: Dict[str, Any]) -> None:
        with self._lock:
            self._global_products[str(product_id)] = dict(data)

    # ── 10.2 Country-Dependent Price Cache ────────────────────────────────────

    def get_country_price(self, product_id: str, country: str) -> Optional[Dict[str, Any]]:
        key = (str(product_id), country.strip().upper())
        with self._lock:
            val = self._country_prices.get(key)
            return dict(val) if val is not None else None

    def set_country_price(self, product_id: str, country: str, price_data: Dict[str, Any]) -> None:
        key = (str(product_id), country.strip().upper())
        with self._lock:
            self._country_prices[key] = dict(price_data)

    def get_shipping_fee(
        self,
        product_id: str,
        sku_id: str,
        country: str,
        currency: str,
    ) -> Optional[str]:
        key = (
            str(product_id),
            str(sku_id),
            country.strip().upper(),
            currency.strip().upper(),
        )
        with self._lock:
            return self._shipping_fees.get(key)

    def set_shipping_fee(
        self,
        product_id: str,
        sku_id: str,
        country: str,
        currency: str,
        shipping_fee: str,
    ) -> None:
        key = (
            str(product_id),
            str(sku_id),
            country.strip().upper(),
            currency.strip().upper(),
        )
        with self._lock:
            self._shipping_fees[key] = str(shipping_fee)

    # ── 10.3 Affiliate Link Cache (Marketer + Interface + Tracking ID) ────────

    def get_affiliate_offers(
        self,
        product_id: str,
        modirateur_id: str,
        interface: str,
        tracking_id: str,
    ) -> Optional[list]:
        key = (str(product_id), str(modirateur_id), interface, _short_hash(tracking_id))
        with self._lock:
            val = self._affiliate_links.get(key)
            return [dict(item) for item in val] if val is not None else None

    def set_affiliate_offers(
        self,
        product_id: str,
        modirateur_id: str,
        interface: str,
        tracking_id: str,
        offers: list,
    ) -> None:
        key = (str(product_id), str(modirateur_id), interface, _short_hash(tracking_id))
        with self._lock:
            existing = self._affiliate_links.get(key) or []
            merged = {item.get("key"): dict(item) for item in existing if item.get("key")}
            merged.update({item.get("key"): dict(item) for item in offers if item.get("key")})
            self._affiliate_links[key] = list(merged.values())

    def get_single_affiliate_link(
        self,
        source_url: str,
        modirateur_id: str,
        interface: str,
        tracking_id: str,
    ) -> Optional[str]:
        key = (_short_hash(source_url), str(modirateur_id), interface, _short_hash(tracking_id))
        with self._lock:
            return self._single_affiliate_links.get(key)

    def set_single_affiliate_link(
        self,
        source_url: str,
        modirateur_id: str,
        interface: str,
        tracking_id: str,
        promotion_link: str,
    ) -> None:
        key = (_short_hash(source_url), str(modirateur_id), interface, _short_hash(tracking_id))
        with self._lock:
            self._single_affiliate_links[key] = promotion_link

    # ── 10.4 Scraping Cache ───────────────────────────────────────────────────

    def get_scraped_product(self, product_id: str, lang: str = "en") -> Optional[Dict[str, Any]]:
        key = (str(product_id), lang.strip().lower())
        with self._lock:
            val = self._scrape_cache.get(key)
            return dict(val) if val is not None else None

    def set_scraped_product(
        self,
        product_id: str,
        data: Dict[str, Any],
        lang: str = "en",
    ) -> None:
        if not data.get("title") and not data.get("image_url"):
            return
        key = (str(product_id), lang.strip().lower())
        with self._lock:
            self._scrape_cache[key] = dict(data)

    # ── 10.5 Targeted Cache Invalidation ──────────────────────────────────────

    def invalidate_marketer_affiliate_links(
        self,
        modirateur_id: str,
        interface: Optional[str] = None,
    ) -> int:
        """Invalidate ONLY affiliate link entries for the specified marketer (and optional interface)."""
        removed = 0
        mid = str(modirateur_id)
        with self._lock:
            keys_offers = [
                k for k in list(self._affiliate_links.keys())
                if k[1] == mid and (interface is None or k[2] == interface)
            ]
            for k in keys_offers:
                self._affiliate_links.pop(k, None)
                removed += 1

            keys_single = [
                k for k in list(self._single_affiliate_links.keys())
                if k[1] == mid and (interface is None or k[2] == interface)
            ]
            for k in keys_single:
                self._single_affiliate_links.pop(k, None)
                removed += 1

        if removed:
            logger.info(
                "Invalidated %d affiliate cache entries for modirateur_id=%s interface=%s",
                removed,
                mid,
                interface or "all",
            )
        return removed

    def detect_and_invalidate_marketer_changes(self, marketer_row: Dict[str, Any]) -> Dict[str, int]:
        """Compare marketer's tracking IDs and API credentials against last seen snapshot.

        If a tracking ID or API credential changed, invalidate ONLY the affected affiliate caches.
        Global product data is preserved.
        """
        mid = str(marketer_row.get("modirateur_id", ""))
        if not mid:
            return {"bot": 0, "app": 0}

        new_fp = {
            "bot_traking_id": _short_hash(str(marketer_row.get("bot_traking_id") or "")),
            "app_traking_id": _short_hash(str(marketer_row.get("app_traking_id") or "")),
            "api_creds": _short_hash(
                f"{marketer_row.get('app_key') or ''}:{marketer_row.get('app_secret') or ''}"
            ),
        }

        invalidated = {"bot": 0, "app": 0}
        with self._lock:
            old_fp = self._marketer_fingerprints.get(mid)
            self._marketer_fingerprints[mid] = new_fp

        if old_fp is None:
            return invalidated

        if old_fp["bot_traking_id"] != new_fp["bot_traking_id"] or old_fp["api_creds"] != new_fp["api_creds"]:
            invalidated["bot"] = self.invalidate_marketer_affiliate_links(mid, interface="bot")
        if old_fp["app_traking_id"] != new_fp["app_traking_id"] or old_fp["api_creds"] != new_fp["api_creds"]:
            invalidated["app"] = self.invalidate_marketer_affiliate_links(mid, interface="app")
        return invalidated

    def stats(self) -> Dict[str, int]:
        with self._lock:
            return {
                "global_products": len(self._global_products),
                "country_prices": len(self._country_prices),
                "shipping_fees": len(self._shipping_fees),
                "affiliate_links": len(self._affiliate_links),
                "single_affiliate_links": len(self._single_affiliate_links),
                "scrape_cache": len(self._scrape_cache),
            }
