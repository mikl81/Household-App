"""Banks connected through Plaid, and the transactions they reported

transactions.source starts empty. It says "bank" once a bank reported the row.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-25
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('bank_connections',
    sa.Column('member_id', sa.Uuid(), nullable=False),
    sa.Column('institution_id', sa.String(length=80), nullable=False),
    sa.Column('institution_name', sa.String(length=255), nullable=False),
    sa.Column('item_id', sa.String(length=255), nullable=False),
    sa.Column('access_token', sa.Text(), nullable=False),
    sa.Column('cursor', sa.Text(), nullable=True),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('accounts', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('needs_reconnect', sa.Boolean(), nullable=False),
    sa.Column('synced_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('household_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], name=op.f('fk_bank_connections_household_id_households'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['member_id'], ['members.id'], name=op.f('fk_bank_connections_member_id_members'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_bank_connections'))
    )
    op.create_index(op.f('ix_bank_connections_household_id'), 'bank_connections', ['household_id'], unique=False)
    op.create_index('uq_bank_connections_item_id', 'bank_connections', ['item_id'], unique=True)
    op.create_table('bank_transactions',
    sa.Column('connection_id', sa.Uuid(), nullable=False),
    sa.Column('plaid_id', sa.String(length=255), nullable=False),
    sa.Column('account_id', sa.String(length=255), nullable=False),
    sa.Column('date', sa.Date(), nullable=False),
    sa.Column('description', sa.String(length=255), nullable=False),
    sa.Column('merchant_key', sa.String(length=255), nullable=False),
    sa.Column('amount_cents', sa.BigInteger(), nullable=False),
    sa.Column('currency', sa.String(length=20), nullable=True),
    sa.Column('category', sa.String(length=80), nullable=False),
    sa.Column('state', sa.Enum('pending', 'review', 'added', 'aside', name='bankstate', native_enum=False, length=20), nullable=False),
    sa.Column('transaction_id', sa.Uuid(), nullable=True),
    sa.Column('created_row', sa.Boolean(), nullable=False),
    sa.Column('saved', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('household_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['connection_id'], ['bank_connections.id'], name=op.f('fk_bank_transactions_connection_id_bank_connections'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], name=op.f('fk_bank_transactions_household_id_households'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['transaction_id'], ['transactions.id'], name=op.f('fk_bank_transactions_transaction_id_transactions'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_bank_transactions'))
    )
    op.create_index(op.f('ix_bank_transactions_connection_id'), 'bank_transactions', ['connection_id'], unique=False)
    op.create_index(op.f('ix_bank_transactions_household_id'), 'bank_transactions', ['household_id'], unique=False)
    op.create_index('ix_bank_transactions_household_id_state', 'bank_transactions', ['household_id', 'state'], unique=False)
    op.create_index(op.f('ix_bank_transactions_transaction_id'), 'bank_transactions', ['transaction_id'], unique=False)
    op.create_index('uq_bank_transactions_household_id_plaid_id', 'bank_transactions', ['household_id', 'plaid_id'], unique=True)
    op.add_column('transactions', sa.Column('source', sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column('transactions', 'source')
    op.drop_index('uq_bank_transactions_household_id_plaid_id', table_name='bank_transactions')
    op.drop_index(op.f('ix_bank_transactions_transaction_id'), table_name='bank_transactions')
    op.drop_index('ix_bank_transactions_household_id_state', table_name='bank_transactions')
    op.drop_index(op.f('ix_bank_transactions_household_id'), table_name='bank_transactions')
    op.drop_index(op.f('ix_bank_transactions_connection_id'), table_name='bank_transactions')
    op.drop_table('bank_transactions')
    op.drop_index('uq_bank_connections_item_id', table_name='bank_connections')
    op.drop_index(op.f('ix_bank_connections_household_id'), table_name='bank_connections')
    op.drop_table('bank_connections')
