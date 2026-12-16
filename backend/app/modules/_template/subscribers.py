"""Reactions to other modules' events. Durable handlers run in the worker."""
# from app.core.events import EventEnvelope, EventTypes, idempotent, on
#
# @on(EventTypes.MEMBER_JOINED)
# @idempotent
# async def handle_member_joined(event: EventEnvelope, db) -> None:
#     ...
