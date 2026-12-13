"""Health and operational status endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/health")
async def health_check(request: Request):
    state = request.app.state
    db_connected = bool(getattr(state, "db_pool", None) and state.db_pool.is_connected)
    schema_report = getattr(state, "schema_report", None)
    bot_manager = getattr(state, "bot_manager", None)
    cache = getattr(state, "cache", None)

    return {
        "status": "ok" if db_connected else "degraded",
        "database_connected": db_connected,
        "schema_healthy": schema_report.is_healthy if schema_report else False,
        "schema_discrepancies": schema_report.discrepancies if schema_report else [],
        "running_bots_count": len(bot_manager.running_bot_ids) if bot_manager else 0,
        "cache_stats": cache.stats() if cache else {},
    }
