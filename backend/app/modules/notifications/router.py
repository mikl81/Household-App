"""Notification routes and the live-update SSE stream."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db, utcnow
from app.core.deps import Member, require_member
from app.core.redis import household_channel

from . import repository
from .models import PushSubscription
from .schemas import NotificationOut, PushSubscriptionIn

router = APIRouter(prefix="/api/h/{household_id}/notifications", tags=["notifications"])
anyone = require_member()


@router.get("", response_model=list[NotificationOut])
async def list_notifications(
    unread: bool = True, member: Member = Depends(anyone), db: AsyncSession = Depends(get_db)
):
    return await repository.list_for_user(db, member.household_id, member.user_id, unread)


@router.post("/{notification_id}/read", status_code=204)
async def mark_read(notification_id: uuid.UUID, member: Member = Depends(anyone), db: AsyncSession = Depends(get_db)):
    n = await repository.get_for_user(db, member.household_id, member.user_id, notification_id)
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    n.read_at = utcnow()
    await db.commit()


@router.post("/push-subscriptions", status_code=201)
async def subscribe_push(body: PushSubscriptionIn, member: Member = Depends(anyone), db: AsyncSession = Depends(get_db)):
    db.add(PushSubscription(household_id=member.household_id, user_id=member.user_id, **body.model_dump()))
    await db.commit()
    return {"ok": True}


@router.get("/stream")
async def stream(request: Request, member: Member = Depends(anyone)):
    """Server-sent events: every domain event in this household, for live pop-ups and refresh."""
    redis = getattr(request.app.state, "redis", None)
    if redis is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Live updates unavailable")

    async def events():
        pubsub = redis.pubsub()
        await pubsub.subscribe(household_channel(member.household_id))
        try:
            async for msg in pubsub.listen():
                if await request.is_disconnected():
                    break
                if msg["type"] == "message":
                    data = msg["data"].decode() if isinstance(msg["data"], bytes) else msg["data"]
                    yield f"data: {data}\n\n"
        finally:
            await pubsub.unsubscribe()

    return StreamingResponse(events(), media_type="text/event-stream")
