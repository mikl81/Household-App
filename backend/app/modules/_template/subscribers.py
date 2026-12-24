"""Reactions to other modules' events. Durable handlers run in the worker."""
# from app.core.events import EventEnvelope, EventTypes, idempotent, on
#
# @on(EventTypes.MEMBER_REMOVED)
# @idempotent
# async def handle_member_removed(event: EventEnvelope, db) -> None:
#     ...
