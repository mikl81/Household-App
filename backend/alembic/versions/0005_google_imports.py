"""Import Google Calendar entries as items

google_events was only a copy of what is in Google, so it goes. Calendars that are already ticked are
imported at the worker's next round, a few minutes after updating. Connected accounts stay connected.

Imported bills may lack an amount or category until someone fills them in, so the check on items now
only keeps those two off everything that isn't a bill.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-25
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None

NEW_CHECK = "type = 'bill' OR (amount_cents IS NULL AND category_id IS NULL)"
OLD_CHECK = "(type = 'bill') = (amount_cents IS NOT NULL AND category_id IS NOT NULL)"


def _check(rule: str) -> None:
    op.drop_constraint(op.f('ck_items_bill_fields'), 'items', type_='check')
    op.create_check_constraint(op.f('ck_items_bill_fields'), 'items', rule)


def upgrade() -> None:
    op.drop_table('google_events')
    op.add_column('items', sa.Column('source', sa.String(length=20), nullable=True))
    # The old check let half a bill sit on other kinds. The app never saved one, but one would stop the update.
    op.execute("UPDATE items SET amount_cents = NULL, category_id = NULL WHERE type <> 'bill'")
    _check(NEW_CHECK)
    op.create_table('google_imports',
    sa.Column('key', sa.String(length=64), nullable=False),
    sa.Column('calendar_id', sa.Uuid(), nullable=True),
    sa.Column('item_id', sa.Uuid(), nullable=True),
    sa.Column('on_date', sa.Date(), nullable=False),
    sa.Column('saved', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('household_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['calendar_id'], ['google_calendars.id'], name=op.f('fk_google_imports_calendar_id_google_calendars'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], name=op.f('fk_google_imports_household_id_households'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['item_id'], ['items.id'], name=op.f('fk_google_imports_item_id_items'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_google_imports'))
    )
    op.create_index(op.f('ix_google_imports_calendar_id'), 'google_imports', ['calendar_id'], unique=False)
    op.create_index(op.f('ix_google_imports_household_id'), 'google_imports', ['household_id'], unique=False)
    op.create_index(op.f('ix_google_imports_item_id'), 'google_imports', ['item_id'], unique=False)
    op.create_index('uq_google_imports_household_id_key', 'google_imports', ['household_id', 'key'], unique=True)


def downgrade() -> None:
    """Imported items stay, as ordinary ones. Bills without an amount or category become tasks."""
    op.drop_table('google_imports')
    op.execute(
        "UPDATE items SET type = 'task', amount_cents = NULL, category_id = NULL "
        "WHERE type = 'bill' AND (amount_cents IS NULL OR category_id IS NULL)"
    )
    _check(OLD_CHECK)
    op.drop_column('items', 'source')
    op.create_table('google_events',
    sa.Column('calendar_id', sa.Uuid(), nullable=False),
    sa.Column('google_id', sa.String(length=1024), nullable=False),
    sa.Column('ical_uid', sa.String(length=1024), nullable=False),
    sa.Column('starts_on', sa.Date(), nullable=False),
    sa.Column('ends_on', sa.Date(), nullable=False),
    sa.Column('start_time', sa.Time(), nullable=True),
    sa.Column('end_time', sa.Time(), nullable=True),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('where', sa.String(length=255), nullable=False),
    sa.Column('notes', sa.Text(), nullable=False),
    sa.Column('url', sa.Text(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('household_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['calendar_id'], ['google_calendars.id'], name=op.f('fk_google_events_calendar_id_google_calendars'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], name=op.f('fk_google_events_household_id_households'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_google_events'))
    )
    op.create_index(op.f('ix_google_events_household_id'), 'google_events', ['household_id'], unique=False)
    op.create_index('ix_google_events_household_id_starts_on', 'google_events', ['household_id', 'starts_on'], unique=False)
    op.create_index('uq_google_events_calendar_id_google_id', 'google_events', ['calendar_id', 'google_id'], unique=True)
