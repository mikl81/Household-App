import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from .models import Notification, NotificationKind


def notify(
    db: AsyncSession,
    household_id: uuid.UUID,
    user_ids: list[uuid.UUID],
    kind: NotificationKind,
    title: str,
    source_event_id: uuid.UUID,
    body: str | None = None,
    link: str | None = None,
) -> None:
    for uid in user_ids:
        db.add(Notification(
            household_id=household_id, user_id=uid, kind=kind, title=title,
            body=body, link=link, source_event_id=source_event_id,
        ))


def money(cents: int) -> str:
    return f"${cents / 100:,.2f}"  # display only; never used for arithmetic
