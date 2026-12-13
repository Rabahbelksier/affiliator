"""External scraping API fallback service (Section 8.1).

Strictly calls the external scraping API configured via BOT_SCRAPE_URL and SCRAPE_API_KEY.
Extracts ONLY product title and product image when the AliExpress API fails to provide them.
Never performs local HTML scraping as a fallback.
"""

from __future__ import annotations

import logging
from typing import Dict, Optional
from urllib.parse import urlencode

import httpx

from backend.config import Settings
from backend.services.cache import PlatformCache

logger = logging.getLogger("backend.services.scraper")


class ExternalScraperService:
    """Calls external BOT_SCRAPE_URL/scrape?product_id=...&key=... with caching."""

    def __init__(
        self,
        settings: Settings,
        cache: PlatformCache,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self._settings = settings
        self._cache = cache
        self._http_client = http_client

    async def scrape_title_and_image(
        self,
        product_id: str,
        lang: str = "en",
    ) -> Dict[str, Optional[str]]:
        empty: Dict[str, Optional[str]] = {"title": None, "image_url": None}

        cached = self._cache.get_scraped_product(product_id, lang=lang)
        if cached is not None:
            return cached

        base_url = self._settings.bot_scrape_url.rstrip("/")
        if not base_url:
            logger.info("External scraping skipped for product %s: BOT_SCRAPE_URL is not configured", product_id)
            return empty

        query = urlencode({
            "product_id": str(product_id),
            "key": self._settings.scrape_api_key,
        })
        target_url = f"{base_url}/scrape?{query}"

        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=15.0)
        try:
            resp = await client.get(target_url)
            if resp.status_code != 200:
                logger.warning(
                    "External scraping API returned HTTP %d for product %s",
                    resp.status_code,
                    product_id,
                )
                return empty

            payload = resp.json()
            if isinstance(payload, dict) and payload.get("error"):
                logger.warning(
                    "External scraping API returned error for product %s: %s",
                    product_id,
                    payload.get("error"),
                )
                return empty

            title = (payload.get("title") or "").strip() or None
            image_url = (payload.get("image_url") or "").strip() or None
            if image_url and image_url.startswith("//"):
                image_url = f"https:{image_url}"

            result = {"title": title, "image_url": image_url}
            if title or image_url:
                self._cache.set_scraped_product(product_id, result, lang=lang)
            return result
        except Exception as exc:
            logger.error("External scraping API request failed for product %s: %s", product_id, exc)
            return empty
        finally:
            if owns_client:
                await client.aclose()
