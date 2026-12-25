"""Income on the calendar

A sixth kind of item with the amount expected, and a link to the transaction it became once received.
Paychecks already imported from Google are sorted again at the worker's next round.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-25
"""

from alembic import op
import sqlalchemy as sa

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None

OLD_KINDS = ('event', 'task', 'errand', 'chore', 'bill')
OLD_CHECK = "type = 'bill' OR (amount_cents IS NULL AND category_id IS NULL)"
NEW_CHECK = "(type IN ('bill', 'income') OR amount_cents IS NULL) AND (type = 'bill' OR category_id IS NULL)"


def _kinds(kinds: tuple[str, ...], check: str) -> None:
    """Swap the list of kinds. Postgres can't use a kind added to an existing list until the update is over."""
    op.drop_constraint(op.f('ck_items_bill_fields'), 'items', type_='check')
    op.drop_constraint(op.f('ck_items_chore_picture'), 'items', type_='check')
    op.execute("ALTER TYPE item_type RENAME TO item_type_old")
    sa.Enum(*kinds, name='item_type').create(op.get_bind())
    op.execute("ALTER TABLE items ALTER COLUMN type TYPE item_type USING type::text::item_type")
    op.execute("DROP TYPE item_type_old")
    op.create_check_constraint(op.f('ck_items_bill_fields'), 'items', check)
    op.create_check_constraint(op.f('ck_items_chore_picture'), 'items', "picture IS NULL OR type = 'chore'")


def upgrade() -> None:
    _kinds((*OLD_KINDS, 'income'), NEW_CHECK)
    op.add_column('items', sa.Column('transaction_id', sa.Uuid(), nullable=True))
    op.add_column('items', sa.Column('made_transaction', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column('items', 'made_transaction', server_default=None)
    op.create_foreign_key(
        op.f('fk_items_transaction_id_transactions'), 'items', 'transactions', ['transaction_id'], ['id'], ondelete='SET NULL'
    )
    op.create_index('uq_items_transaction_id', 'items', ['transaction_id'], unique=True)


def downgrade() -> None:
    """Income becomes events. The transactions it added to the budget stay."""
    op.drop_index('uq_items_transaction_id', table_name='items')
    op.drop_constraint(op.f('fk_items_transaction_id_transactions'), 'items', type_='foreignkey')
    op.drop_column('items', 'made_transaction')
    op.drop_column('items', 'transaction_id')
    op.execute("UPDATE items SET type = 'event', amount_cents = NULL, done = false WHERE type = 'income'")
    # What the import last saved has to say the same, or it would take the change for someone's own.
    op.execute(
        "UPDATE google_imports SET saved = saved || '{\"type\": \"event\", \"amount\": null, \"done\": false}'::jsonb "
        "WHERE saved->>'type' = 'income'"
    )
    _kinds(OLD_KINDS, OLD_CHECK)
