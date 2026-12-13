"""Shared AliExpress URL validation, product ID extraction, and short-link resolution.

Reuses the exact proven logic from offresupdate (server/routes.ts) and
Rabah_coupons_bot_v3 (utils/parser.py) in a single async Python service.
"""

from __future__ import annotations

import logging
import re
from typing import List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urljoin, urlparse

import httpx

from backend.services.cache import PlatformCache

logger = logging.getLogger("backend.services.url_parser")

_URL_PATTERN = re.compile(
    r"https?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+"
)

_ALIEXPRESS_DOMAINS = (
    "aliexpress.com",
    "aliexpress.us",
    "aliexpress.ru",
    "alix.live",
    "s.click.aliexpress.com",
    "a.aliexpress.com",
)

_SHORT_LINK_HOSTS = {
    "a.aliexpress.com",
    "s.click.aliexpress.com",
    "alix.live",
}

_REDIRECT_STATUSES = {301, 302, 303, 307, 308}

_PRODUCT_ID_PATTERNS = [
    re.compile(r"[?&]productIds?=(\d+)"),
    re.compile(r"/item/(\d+)\.(?:html|htm)"),
    re.compile(r"/item/(\d+)(?:\?|$|/)"),
    re.compile(r"/product/(\d+)"),
    re.compile(r"/i/(\d+)"),
    re.compile(r"/p/[^/]+/index\.html[?&]productIds?=(\d+)"),
    re.compile(r"/ssr/.*?[?&]productIds?=(\d+)"),
    re.compile(r"/[a-z0-9]+\.html\?.*?productId(?:s)?=(\d+)"),
]

_HTML_ITEM_PATTERN = re.compile(r"aliexpress\.com/item/(\d{10,20})\.html")

_MOBILE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 13; Pixel 7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Mobile Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}


def extract_aliexpress_urls(text: str) -> List[str]:
    """Extract all unique AliExpress URLs from arbitrary text in original order."""
    urls: List[str] = []
    seen = set()
    for raw_url in _URL_PATTERN.findall(text or ""):
        lowered = raw_url.lower()
        if not any(domain in lowered for domain in _ALIEXPRESS_DOMAINS):
            continue
        cleaned = raw_url.rstrip(").,;:!?'\"»›]}")
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            urls.append(cleaned)
    return urls


def extract_aliexpress_url(text: str) -> Optional[str]:
    """Return the first AliExpress URL found in text, or None."""
    urls = extract_aliexpress_urls(text)
    return urls[0] if urls else None


def is_supported_aliexpress_url(text: str) -> bool:
    return extract_aliexpress_url(text) is not None


def _match_product_id(url: str) -> Optional[str]:
    for pattern in _PRODUCT_ID_PATTERNS:
        m = pattern.search(url)
        if m:
            return m.group(1)
    return None


def _decode_nested(value: str) -> str:
    decoded = value
    for _ in range(3):
        nxt = unquote(decoded)
        if nxt == decoded:
            break
        decoded = nxt
    return decoded


def extract_product_id_from_redirect(url: str) -> Optional[str]:
    """Extract a product ID from a URL or embedded redirect/cookie-sync destination."""
    # Check star.aliexpress.com redirectUrl & cookie-sync xman_goto FIRST to avoid
    # false positives on timestamp-like query params such as aff_fcid.
    try:
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
    except ValueError:
        query = {}

    for param in ("xman_goto", "redirectUrl", "redirect_url", "url"):
        for val in query.get(param, ()):
            decoded = _decode_nested(val)
            pid = _match_product_id(decoded)
            if pid:
                return pid

    pid = _match_product_id(url)
    if pid:
        return pid

    decoded_full = _decode_nested(url)
    if decoded_full != url:
        return _match_product_id(decoded_full)
    return None


def _is_short_link(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return False
    return host in _SHORT_LINK_HOSTS


def canonicalize_product_url(product_id: str) -> str:
    return f"https://www.aliexpress.com/item/{product_id}.html"


async def resolve_product_id_and_url(
    raw_input: str,
    cache: Optional[PlatformCache] = None,
    http_client: Optional[httpx.AsyncClient] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """Validate an AliExpress URL, resolve short links hop-by-hop if needed, and return (product_id, canonical_url)."""
    clean_url = extract_aliexpress_url(raw_input)
    if not clean_url:
        return None, None

    if cache:
        cached_pid = cache.get_url_product_id(clean_url)
        if cached_pid:
            return cached_pid, canonicalize_product_url(cached_pid)

    direct_pid = extract_product_id_from_redirect(clean_url)
    if direct_pid:
        if cache:
            cache.set_url_product_id(clean_url, direct_pid)
        return direct_pid, canonicalize_product_url(direct_pid)

    # Follow redirects manually one hop at a time (guards against AliExpress cookie-sync loops)
    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=8.0, follow_redirects=False)
    try:
        current_url = clean_url
        visited = set()
        for _ in range(12):
            if current_url in visited:
                logger.warning("Redirect loop detected while resolving %s", current_url)
                break
            visited.add(current_url)

            try:
                method = "GET" if _is_short_link(current_url) else "HEAD"
                resp = await client.request(
                    method,
                    current_url,
                    headers=_MOBILE_HEADERS,
                    follow_redirects=False,
                )
            except Exception as exc:
                logger.warning("Short-link resolution failed for %s: %s", clean_url, exc)
                break

            location = resp.headers.get("location")
            if location:
                next_url = urljoin(current_url, location)
                pid = extract_product_id_from_redirect(next_url)
                if pid:
                    if cache:
                        cache.set_url_product_id(clean_url, pid)
                    return pid, canonicalize_product_url(pid)
                current_url = next_url
                if resp.status_code not in _REDIRECT_STATUSES:
                    break
                continue

            # No Location header: inspect response URL and HTML body if GET
            pid = extract_product_id_from_redirect(str(resp.url))
            if not pid and resp.request.method == "GET":
                html_text = resp.text or ""
                m = _HTML_ITEM_PATTERN.search(html_text)
                if m:
                    pid = m.group(1)
                else:
                    pid = extract_product_id_from_redirect(html_text)
            if pid:
                if cache:
                    cache.set_url_product_id(clean_url, pid)
                return pid, canonicalize_product_url(pid)
            break
    finally:
        if owns_client:
            await client.aclose()

    return None, None
