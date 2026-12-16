"""Budget worker jobs: recurring posting, bill-due reminders, month rollover."""
from datetime import date, timedelta

from arq.cron import cron
from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.events import EventEnvelope, EventTypes, period_id, publish

from .models import RecurringBill
from .service import bill_due_dates


async def check_bills_due(ctx) -> int:
    """Publish BillDue for each bill whose reminder window starts today. Daily."""
    today = date.today()
    published = 0
    async with SessionLocal() as db:
        for bill in await db.scalars(select(RecurringBill)):
            remind_on = today + timedelta(days=bill.remind_days_before)
            if remind_on in bill_due_dates(bill, remind_on, remind_on + timedelta(days=1)):
                await publish(
                    db,
                    EventEnvelope(
                        # Deterministic: one BillDue per bill per due date, even on retry.
                        id=period_id(f"billdue:{bill.id}:{remind_on}"),
                        type=EventTypes.BILL_DUE,
                        household_id=bill.household_id,
                        payload={
                            "bill_id": str(bill.id),
                            "name": bill.name,
                            "amount_cents": bill.amount_cents,
                            "due_on": remind_on.isoformat(),
                        },
                    ),
                )
                published += 1
        await db.commit()
    return published


async def post_recurring_transactions(ctx) -> None:
    """Post today's autopost bills as transactions. Daily. Key: recurring:{bill}:{date}."""
    # TODO: for bills with autopost, insert a Transaction with external_id = period key.


async def rollover_month(ctx) -> None:
    """Close the month and carry unspent allocations forward for rollover categories. Nightly."""
    # TODO: on the 1st, for each Category.rollover, set next month's carried_over_cents.


JOBS = [check_bills_due, post_recurring_transactions, rollover_month]
CRON_JOBS = [
    cron(check_bills_due, hour={7}, minute={0}, unique=True),
    cron(post_recurring_transactions, hour={6}, minute={0}, unique=True),
    cron(rollover_month, hour={0}, minute={15}, unique=True),
]
