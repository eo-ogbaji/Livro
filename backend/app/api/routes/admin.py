"""Admin API routes — requires admin user."""
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import Match, Alert, Prediction, MomentumScore, LiveStatsSnapshot, MatchStatus
from app.db.redis_client import get_redis, RedisCache
from app.services.websocket_manager import manager

router = APIRouter(prefix="/admin", tags=["admin"])


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    # In production, check user.is_admin from DB
    return user


@router.get("/health")
async def health_check(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
) -> Dict[str, Any]:
    """System health check."""
    db_ok = False
    redis_ok = False

    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        pass

    try:
        redis = await get_redis()
        await redis.ping()
        redis_ok = True
    except Exception:
        pass

    return {
        "status": "ok" if (db_ok and redis_ok) else "degraded",
        "database": "ok" if db_ok else "error",
        "redis": "ok" if redis_ok else "error",
        "ws_connections": manager.total_connections,
        "ws_active_matches": manager.active_match_count,
    }


@router.get("/stats")
async def system_stats(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
) -> Dict[str, Any]:
    """Aggregated system statistics."""
    live_count = await db.scalar(
        select(func.count()).where(Match.status.in_([MatchStatus.LIVE, MatchStatus.HALFTIME]))
    )
    total_matches = await db.scalar(select(func.count(Match.id)))
    total_alerts = await db.scalar(select(func.count(Alert.id)))
    total_predictions = await db.scalar(select(func.count(Prediction.id)))
    total_snapshots = await db.scalar(select(func.count(LiveStatsSnapshot.id)))

    redis = await get_redis()
    cache = RedisCache(redis)
    redis_info = await redis.info("memory")

    return {
        "live_matches": live_count,
        "total_matches": total_matches,
        "total_alerts": total_alerts,
        "total_predictions": total_predictions,
        "total_snapshots": total_snapshots,
        "redis_memory_used_mb": round(redis_info.get("used_memory", 0) / 1024 / 1024, 2),
        "ws_total_connections": manager.total_connections,
    }


@router.post("/cache/flush")
async def flush_cache(_: dict = Depends(require_admin)) -> Dict[str, str]:
    """Flush Redis cache (not pub/sub subscriptions)."""
    redis = await get_redis()
    keys = await redis.keys("livro:*")
    match_keys = [k for k in keys if "match_state:" in k or "match_detail:" in k or "live_matches_list" in k]
    if match_keys:
        await redis.delete(*match_keys)
    return {"flushed": str(len(match_keys)), "status": "ok"}


@router.get("/ingestion/status")
async def ingestion_status(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_admin),
) -> Dict[str, Any]:
    """Check ingestion health."""
    from datetime import datetime, timezone, timedelta
    recent_cutoff = datetime.now(timezone.utc) - timedelta(minutes=5)

    recent_snapshots = await db.scalar(
        select(func.count(LiveStatsSnapshot.id))
        .where(LiveStatsSnapshot.captured_at >= recent_cutoff)
    )
    recent_predictions = await db.scalar(
        select(func.count(Prediction.id))
        .where(Prediction.generated_at >= recent_cutoff)
    )

    return {
        "snapshots_last_5min": recent_snapshots,
        "predictions_last_5min": recent_predictions,
        "ingestion_active": recent_snapshots > 0,
    }
