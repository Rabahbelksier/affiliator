"""FastAPI endpoints for the Expo mobile applications (Sections 15-19 & 21)."""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from backend.config import SUPPORTED_COUNTRIES, SUPPORTED_LANGUAGES
from backend.services.offer_service import OfferNotFoundError
from backend.services.product_service import InvalidAliExpressUrlError

logger = logging.getLogger("backend.routers.app_api")

router = APIRouter(prefix="/api/v1/app", tags=["expo-app"])


class AppUserSyncRequest(BaseModel):
    modirateur_id: str = Field(..., min_length=1, max_length=64)
    android_id: str = Field(..., min_length=1, max_length=128)
    user_name: str = Field(..., min_length=1, max_length=120)
    language: str = Field(default="ar")
    country: str = Field(default="DZ")


class AppUserRestoreRequest(BaseModel):
    modirateur_id: str = Field(..., min_length=1, max_length=64)
    android_id: str = Field(..., min_length=1, max_length=128)


class ProcessProductRequest(BaseModel):
    modirateur_id: str = Field(..., min_length=1, max_length=64)
    android_id: str = Field(..., min_length=1, max_length=128)
    url: str = Field(..., min_length=5, max_length=2048)
    country: str = Field(default="DZ")
    language: str = Field(default="ar")
    user_name: str = Field(default="")


class OfferDetailsLookupRequest(BaseModel):
    modirateur_id: str = Field(..., min_length=1, max_length=64)
    android_id: str = Field(..., min_length=1, max_length=128)
    country: str = Field(default="DZ")
    language: str = Field(default="ar")
    user_name: str = Field(default="")


class OfferFavoriteRequest(BaseModel):
    modirateur_id: str = Field(..., min_length=1, max_length=64)
    android_id: str = Field(..., min_length=1, max_length=128)
    is_favorite: bool


class CacheInvalidateRequest(BaseModel):
    modirateur_id: str = Field(..., min_length=1, max_length=64)
    interface: Optional[str] = Field(default=None)


def _require_db(request: Request) -> None:
    if not getattr(request.app.state, "db_pool", None) or not request.app.state.db_pool.is_connected:
        raise HTTPException(
            status_code=503,
            detail="Database service is currently unavailable. Please try again shortly.",
        )


def _validate_country_lang(country: str, language: str) -> tuple[str, str]:
    cc = (country or "DZ").strip().upper()
    if cc not in SUPPORTED_COUNTRIES:
        raise HTTPException(status_code=400, detail=f"Unsupported country code: {cc}")
    lang = (language or "ar").strip().lower()
    if lang not in SUPPORTED_LANGUAGES:
        raise HTTPException(status_code=400, detail=f"Unsupported language: {lang}")
    return cc, lang


@router.post("/users/sync")
async def sync_app_user(payload: AppUserSyncRequest, request: Request):
    """Create or update this device's app-user record for the selected marketer."""
    _require_db(request)
    cc, lang = _validate_country_lang(payload.country, payload.language)
    repo = request.app.state.repo

    # Accept either the internal ID or its browser URL alias, but persist the ID.
    ctx = await request.app.state.subscription_resolver.resolve(
        payload.modirateur_id.strip(),
        interface="app",
    )
    user_row = await repo.upsert_app_user(
        modirateur_id=ctx.original_modirateur_id,
        android_id=payload.android_id.strip(),
        user_name=payload.user_name.strip(),
        language=lang,
        country=cc,
    )
    return {"user": user_row}


@router.post("/users/restore")
async def restore_app_user(payload: AppUserRestoreRequest, request: Request):
    """Restore the profile for this marketer or copy it from another marketer."""
    _require_db(request)
    try:
        ctx = await request.app.state.subscription_resolver.resolve(
            payload.modirateur_id.strip(),
            interface="app",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    user = await request.app.state.repo.restore_app_user_profile(
        modirateur_id=ctx.original_modirateur_id,
        android_id=payload.android_id.strip(),
    )
    if not user:
        return {"user": None}

    return {
        "user": {
            "user_name": user.get("user_name") or "",
            "language": user.get("language") or "ar",
            "country": user.get("country") or "DZ",
        }
    }


@router.get("/bootstrap/{modirateur_id}")
async def bootstrap_app(
    modirateur_id: str,
    request: Request,
    country: str = Query(default="DZ"),
    language: str = Query(default="ar"),
):
    """Return marketer branding, design_app links, sharing texts, and filtered offer cards.

    Called on app launch and on country/language change (Section 15.2, 15.3, 19).
    Uses independent subscription_app fallback rule without mutating user's original modirateur_id.
    """
    _require_db(request)
    cc, lang = _validate_country_lang(country, language)

    resolver = request.app.state.subscription_resolver
    repo = request.app.state.repo
    offer_service = request.app.state.offer_service

    try:
        ctx = await resolver.resolve(modirateur_id, interface="app")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    design_app = await repo.get_design_app(ctx.effective_modirateur_id) or {}
    app_owner = await repo.get_marketer(ctx.original_modirateur_id) or {}
    offers_payload = await offer_service.list_offer_cards(
        modirateur_id=modirateur_id,
        interface="app",
        country=cc,
    )

    marketer = ctx.marketer
    response_body = {
        "original_modirateur_id": ctx.original_modirateur_id,
        "effective_modirateur_id": ctx.effective_modirateur_id,
        "app_name": marketer.get("user_name") or "Offres 365",
        "link_page": (app_owner.get("link_page") or "").strip(),
        "country": cc,
        "language": lang,
        "sharing_ar": design_app.get("sharing_ar") or "",
        "sharing_en": design_app.get("sharing_en") or "",
        "social_links": {
            "telegram_link": design_app.get("telegram_link") or "",
            "facebook_link": design_app.get("facebook_link") or "",
            "instagram_link": design_app.get("instagram_link") or "",
            "bot_link": design_app.get("bot_link") or marketer.get("link_bot") or "",
        },
        "offers": offers_payload["offers"],
    }

    # Content hash so the mobile app updates only when data actually changed (Section 19)
    version_hash = hashlib.sha256(
        json.dumps(response_body, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:16]
    response_body["version"] = version_hash
    return response_body


@router.get("/update-info/{modirateur_id}")
async def get_app_update_info(modirateur_id: str, request: Request):
    """Return default-marketer update messaging and this app's marketer link."""
    _require_db(request)
    repo = request.app.state.repo
    marketer_id = modirateur_id.strip()
    marketer = await repo.get_marketer(marketer_id)
    if not marketer:
        marketer = await repo.get_marketer_by_utilisateur(marketer_id)
    if not marketer:
        raise HTTPException(status_code=404, detail="Marketer not found")

    default_marketer = await repo.get_marketer("00000")
    if not default_marketer:
        raise HTTPException(status_code=404, detail="Default marketer update settings not found")

    return {
        "version": default_marketer.get("version") or "",
        "text_version_ar": default_marketer.get("text_version_ar") or "",
        "text_version_en": default_marketer.get("text_version_en") or "",
        "link_page": marketer.get("link_page") or "",
    }


@router.post("/products/process")
async def process_product(payload: ProcessProductRequest, request: Request):
    """Process an AliExpress product URL via the shared ProductService (Section 16)."""
    _require_db(request)
    cc, lang = _validate_country_lang(payload.country, payload.language)
    product_service = request.app.state.product_service

    try:
        return await product_service.process_product_url(
            raw_url=payload.url,
            modirateur_id=payload.modirateur_id.strip(),
            interface="app",
            user_identity=payload.android_id.strip(),
            country=cc,
            language=lang,
            user_name=payload.user_name.strip(),
            count_request=True,
        )
    except InvalidAliExpressUrlError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger.error("Error in /api/v1/app/products/process: %s", exc)
        raise HTTPException(status_code=502, detail="Failed to process AliExpress product link")


@router.get("/offers/{offer_id}")
async def get_offer_details(
    offer_id: int,
    request: Request,
    modirateur_id: str = Query(...),
    android_id: str = Query(...),
    country: str = Query(default="DZ"),
    language: str = Query(default="ar"),
    user_name: str = Query(default=""),
):
    """Retrieve single offer details strictly by database id (Section 17).

    Returns 404 with a clear unavailable_offer code if the offer has been deleted.
    """
    return await _load_offer_details(
        offer_id=offer_id,
        request=request,
        modirateur_id=modirateur_id,
        android_id=android_id,
        country=country,
        language=language,
        user_name=user_name,
        count_request=True,
    )


@router.post("/offers/{offer_id}/preload")
async def preload_offer_details(
    offer_id: int,
    payload: OfferDetailsLookupRequest,
    request: Request,
):
    """Fetch offer details for local cache without incrementing app usage."""
    return await _load_offer_details(
        offer_id=offer_id,
        request=request,
        modirateur_id=payload.modirateur_id,
        android_id=payload.android_id,
        country=payload.country,
        language=payload.language,
        user_name=payload.user_name,
        count_request=False,
    )


@router.post("/offers/{offer_id}/favorite")
async def set_offer_favorite(
    offer_id: int,
    payload: OfferFavoriteRequest,
    request: Request,
):
    """Set this app installation's favorite state without syncing its snapshots."""
    _require_db(request)
    result = await request.app.state.repo.set_app_offer_favorite(
        offer_id=offer_id,
        modirateur_id=payload.modirateur_id.strip(),
        android_id=payload.android_id.strip(),
        is_favorite=payload.is_favorite,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Offer not found for this marketer")
    return result


async def _load_offer_details(
    *,
    offer_id: int,
    request: Request,
    modirateur_id: str,
    android_id: str,
    country: str,
    language: str,
    user_name: str,
    count_request: bool,
):
    _require_db(request)
    cc, lang = _validate_country_lang(country, language)
    offer_service = request.app.state.offer_service

    try:
        return await offer_service.get_offer_details_by_id(
            offer_id=offer_id,
            modirateur_id=modirateur_id.strip(),
            interface="app",
            user_identity=android_id.strip(),
            country=cc,
            language=lang,
            user_name=user_name.strip(),
            count_request=count_request,
        )
    except OfferNotFoundError:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "unavailable_offer",
                "message_ar": "عذراً، هذا العرض لم يعد متاحاً.",
                "message_en": "Sorry, this offer is no longer available.",
            },
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/cache/invalidate")
async def invalidate_marketer_cache(payload: CacheInvalidateRequest, request: Request):
    """Targeted cache invalidation for a specific marketer without flushing global product data."""
    cache = request.app.state.cache
    removed = cache.invalidate_marketer_affiliate_links(
        modirateur_id=payload.modirateur_id.strip(),
        interface=payload.interface,
    )
    return {"modirateur_id": payload.modirateur_id, "invalidated_entries": removed}
