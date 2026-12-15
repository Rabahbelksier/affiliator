"""FastAPI endpoints for Dynamic Marketer Landing Pages (Section 6.3 & Section 20)."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request

logger = logging.getLogger("backend.routers.landing_api")

router = APIRouter(prefix="/api/v1/landing", tags=["landing-pages"])


@router.get("/marketers")
async def list_public_marketers(request: Request):
    """List marketer IDs and display names (no credentials or private fields exposed)."""
    if not getattr(request.app.state, "db_pool", None) or not request.app.state.db_pool.is_connected:
        raise HTTPException(status_code=503, detail="Database unavailable")
    rows = await request.app.state.repo.list_marketers()
    return {
        "marketers": [
            {
                "modirateur_id": r["modirateur_id"],
                "user_name": r.get("user_name") or r["modirateur_id"],
                "utilisateur": r.get("utilisateur") or "",
            }
            for r in rows
        ]
    }


@router.get("/{marketer_key}")
async def get_landing_page_data(marketer_key: str, request: Request):
    """Return dynamic marketer landing page data using Section 6.3 fallback rule.

    Fallback to '00000' occurs ONLY when BOTH subscription_app AND subscription_bot
    have expired. If at least one subscription is active, original marketer data is used.
    Never exposes secrets, API keys, tracking IDs, tokens, or passwords.
    """
    if not getattr(request.app.state, "db_pool", None) or not request.app.state.db_pool.is_connected:
        raise HTTPException(status_code=503, detail="Database unavailable")

    resolver = request.app.state.subscription_resolver
    repo = request.app.state.repo

    try:
        ctx = await resolver.resolve(marketer_key.strip(), interface="landing")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    marketer = ctx.marketer
    design_app = await repo.get_design_app(ctx.effective_modirateur_id) or {}
    offers = await repo.list_offers_for_marketer(ctx.effective_modirateur_id)

    link_app = (marketer.get("link_app") or "").strip()
    link_app_web = (marketer.get("link_app_web") or "").strip()
    link_bot = (marketer.get("link_bot") or design_app.get("bot_link") or "").strip()

    return {
        "original_modirateur_id": ctx.original_modirateur_id,
        "effective_modirateur_id": ctx.effective_modirateur_id,
        "user_name": marketer.get("user_name") or "Offres 365",
        "link_app": link_app,
        "link_app_web": link_app_web,
        "link_bot": link_bot,
        "has_app_link": bool(link_app),
        "has_app_web_link": bool(link_app_web),
        "has_bot_link": bool(link_bot),
        "sharing_ar": design_app.get("sharing_ar") or "",
        "sharing_en": design_app.get("sharing_en") or "",
        "social_links": {
            "telegram_link": (design_app.get("telegram_link") or "").strip(),
            "facebook_link": (design_app.get("facebook_link") or "").strip(),
            "instagram_link": (design_app.get("instagram_link") or "").strip(),
            "bot_link": link_bot,
        },
        "featured_offers_count": len(offers),
        "featured_offers": [
            {
                "id": o["id"],
                "title": o.get("title") or "",
                "current_price": o.get("current_price") or "",
                "final_price": o.get("final_price") or "",
                "country": o.get("country") or "",
            }
            for o in offers[:6]
        ],
    }
