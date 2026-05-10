from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import Alert, AlertType, AlertSeverity

router = APIRouter(prefix="/alerts", tags=["alerts"])


class AlertResponse(BaseModel):
    id: str
    match_id: str
    minute: Optional[int]
    alert_type: str
    severity: str
    title: str
    message: str
    confidence: Optional[float]
    supporting_stats: Optional[dict]
    is_read: bool
    created_at: Optional[str]

    class Config:
        from_attributes = True


@router.get("/", response_model=List[AlertResponse])
async def list_alerts(
    match_id: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    alert_type: Optional[str] = Query(None),
    unread_only: bool = Query(False),
    limit: int = Query(50, le=200),
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    """List alerts with optional filters."""
    q = select(Alert).order_by(Alert.created_at.desc()).limit(limit)

    if match_id:
        try:
            q = q.where(Alert.match_id == UUID(match_id))
        except ValueError:
            pass

    if severity:
        q = q.where(Alert.severity == AlertSeverity(severity))

    if alert_type:
        q = q.where(Alert.alert_type == AlertType(alert_type))

    if unread_only:
        q = q.where(Alert.is_read == False)

    result = await db.execute(q)
    alerts = result.scalars().all()

    return [
        {
            "id": str(a.id),
            "match_id": str(a.match_id),
            "minute": a.minute,
            "alert_type": a.alert_type.value,
            "severity": a.severity.value,
            "title": a.title,
            "message": a.message,
            "confidence": a.confidence,
            "supporting_stats": a.supporting_stats,
            "is_read": a.is_read,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in alerts
    ]


@router.post("/{alert_id}/read")
async def mark_read(
    alert_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    await db.execute(
        update(Alert).where(Alert.id == UUID(alert_id)).values(is_read=True)
    )
    return {"status": "ok"}


@router.post("/read-all")
async def mark_all_read(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    await db.execute(update(Alert).values(is_read=True))
    return {"status": "ok"}
