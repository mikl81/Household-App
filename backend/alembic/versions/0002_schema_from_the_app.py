"""Database built from the app's screens: 9 tables

Replaces the first schema with the one in the reviewed ERD
(https://claude.ai/artifact/69sCzGWLgrRHoWQf6aTEdG): households, members,
sessions, items, item_people, categories, budget_amounts, transactions and
uploads, plus the outbox the worker uses.

The app has only ever run on sample data, so the old tables are dropped, not
converted. Downgrading drops these tables and puts the first schema back, empty.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24
"""
import importlib.util
from pathlib import Path

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

OLD_ENUMS = [
    'member_role', 'account_kind', 'transaction_source', 'calendar_item_kind',
    'rotation_strategy', 'notification_kind', 'upload_status',
]
NEW_ENUMS = ['item_type', 'chore_picture', 'upload_status']


def _first_schema():
    path = Path(__file__).with_name('0001_initial_schema.py')
    spec = importlib.util.spec_from_file_location('migration_0001', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _drop_types(names: list[str]) -> None:
    for name in names:
        op.execute(f'DROP TYPE IF EXISTS {name}')


def upgrade() -> None:
    _first_schema().downgrade()
    _drop_types(OLD_ENUMS)
    # 0001 has a type of this name too. On a new database both migrations share a connection, and
    # SQLAlchemy 2.1 remembers having made it and skips it here, so make it by hand.
    op.execute("CREATE TYPE upload_status AS ENUM ('reading', 'ready', 'added', 'failed')")

    op.create_table('households',
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('timezone', sa.String(length=64), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_households'))
    )
    op.create_table('processed_events',
    sa.Column('event_id', sa.Uuid(), nullable=False),
    sa.Column('handler', sa.String(length=160), nullable=False),
    sa.Column('processed_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('event_id', 'handler', name=op.f('pk_processed_events'))
    )
    op.create_table('categories',
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('sort_order', sa.Integer(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('household_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], name=op.f('fk_categories_household_id_households'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_categories'))
    )
    op.create_index(op.f('ix_categories_household_id'), 'categories', ['household_id'], unique=False)
    op.create_index('uq_categories_household_id_name', 'categories', ['household_id', sa.literal_column('lower(name)')], unique=True)
    op.create_table('members',
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=True),
    sa.Column('sort_order', sa.Integer(), nullable=False),
    sa.Column('removed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('household_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], name=op.f('fk_members_household_id_households'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_members'))
    )
    op.create_index(op.f('ix_members_household_id'), 'members', ['household_id'], unique=False)
    op.create_index('uq_members_household_id_name', 'members', ['household_id', sa.literal_column('lower(name)')], unique=True)
    op.create_table('outbox_events',
    sa.Column('type', sa.String(length=80), nullable=False),
    sa.Column('payload', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('dispatched_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('household_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], name=op.f('fk_outbox_events_household_id_households'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_outbox_events'))
    )
    op.create_index(op.f('ix_outbox_events_dispatched_at'), 'outbox_events', ['dispatched_at'], unique=False)
    op.create_index(op.f('ix_outbox_events_household_id'), 'outbox_events', ['household_id'], unique=False)
    op.create_index(op.f('ix_outbox_events_type'), 'outbox_events', ['type'], unique=False)
    op.create_table('budget_amounts',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('category_id', sa.Uuid(), nullable=False),
    sa.Column('from_month', sa.Date(), nullable=True),
    sa.Column('amount_cents', sa.BigInteger(), nullable=False),
    sa.CheckConstraint('amount_cents >= 0', name=op.f('ck_budget_amounts_not_negative')),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_budget_amounts_category_id_categories'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_budget_amounts'))
    )
    op.create_index('uq_budget_amounts_category_id_from_month', 'budget_amounts', ['category_id', 'from_month'], unique=True, postgresql_nulls_not_distinct=True)
    op.create_table('items',
    sa.Column('type', sa.Enum('event', 'task', 'errand', 'chore', 'bill', name='item_type'), nullable=False),
    sa.Column('date', sa.Date(), nullable=False),
    sa.Column('time', sa.Time(), nullable=True),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('where', sa.String(length=255), nullable=False),
    sa.Column('notes', sa.Text(), nullable=False),
    sa.Column('color', sa.String(length=40), nullable=True),
    sa.Column('done', sa.Boolean(), nullable=False),
    sa.Column('everyone', sa.Boolean(), nullable=False),
    sa.Column('series_id', sa.Uuid(), nullable=True),
    sa.Column('picture', sa.Enum('clean', 'trash', 'laundry', 'dishes', 'plants', 'vacuum', 'bathroom', 'pet', 'bed', 'cooking', name='chore_picture'), nullable=True),
    sa.Column('amount_cents', sa.BigInteger(), nullable=True),
    sa.Column('category_id', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('household_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("(type = 'bill') = (amount_cents IS NOT NULL AND category_id IS NOT NULL)", name=op.f('ck_items_bill_fields')),
    sa.CheckConstraint("picture IS NULL OR type = 'chore'", name=op.f('ck_items_chore_picture')),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_items_category_id_categories'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], name=op.f('fk_items_household_id_households'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_items'))
    )
    op.create_index(op.f('ix_items_category_id'), 'items', ['category_id'], unique=False)
    op.create_index(op.f('ix_items_household_id'), 'items', ['household_id'], unique=False)
    op.create_index('ix_items_household_id_date', 'items', ['household_id', 'date'], unique=False)
    op.create_index(op.f('ix_items_series_id'), 'items', ['series_id'], unique=False)
    op.create_table('sessions',
    sa.Column('id', sa.String(length=128), nullable=False),
    sa.Column('member_id', sa.Uuid(), nullable=False),
    sa.Column('csrf_token', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['member_id'], ['members.id'], name=op.f('fk_sessions_member_id_members'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sessions'))
    )
    op.create_index(op.f('ix_sessions_member_id'), 'sessions', ['member_id'], unique=False)
    op.create_table('uploads',
    sa.Column('uploaded_by', sa.Uuid(), nullable=False),
    sa.Column('filename', sa.String(length=255), nullable=False),
    sa.Column('content_type', sa.String(length=80), nullable=False),
    sa.Column('storage_path', sa.String(length=500), nullable=True),
    sa.Column('status', postgresql.ENUM('reading', 'ready', 'added', 'failed', name='upload_status', create_type=False), nullable=False),
    sa.Column('found', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('picture_deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('household_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], name=op.f('fk_uploads_household_id_households'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['uploaded_by'], ['members.id'], name=op.f('fk_uploads_uploaded_by_members'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_uploads'))
    )
    op.create_index(op.f('ix_uploads_household_id'), 'uploads', ['household_id'], unique=False)
    op.create_table('item_people',
    sa.Column('item_id', sa.Uuid(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('member_id', sa.Uuid(), nullable=True),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.ForeignKeyConstraint(['item_id'], ['items.id'], name=op.f('fk_item_people_item_id_items'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['member_id'], ['members.id'], name=op.f('fk_item_people_member_id_members'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('item_id', 'position', name=op.f('pk_item_people'))
    )
    op.create_index(op.f('ix_item_people_member_id'), 'item_people', ['member_id'], unique=False)
    op.create_table('transactions',
    sa.Column('date', sa.Date(), nullable=False),
    sa.Column('description', sa.String(length=255), nullable=False),
    sa.Column('category_id', sa.Uuid(), nullable=True),
    sa.Column('is_income', sa.Boolean(), nullable=False),
    sa.Column('amount_cents', sa.BigInteger(), nullable=False),
    sa.Column('upload_id', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('household_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('NOT is_income OR amount_cents > 0', name=op.f('ck_transactions_income_positive')),
    sa.CheckConstraint('is_income = (category_id IS NULL)', name=op.f('ck_transactions_income_or_category')),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_transactions_category_id_categories'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], name=op.f('fk_transactions_household_id_households'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['upload_id'], ['uploads.id'], name=op.f('fk_transactions_upload_id_uploads'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_transactions'))
    )
    op.create_index(op.f('ix_transactions_category_id'), 'transactions', ['category_id'], unique=False)
    op.create_index(op.f('ix_transactions_household_id'), 'transactions', ['household_id'], unique=False)
    op.create_index('ix_transactions_household_id_date', 'transactions', ['household_id', 'date'], unique=False)
    op.create_index(op.f('ix_transactions_upload_id'), 'transactions', ['upload_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_transactions_upload_id'), table_name='transactions')
    op.drop_index('ix_transactions_household_id_date', table_name='transactions')
    op.drop_index(op.f('ix_transactions_household_id'), table_name='transactions')
    op.drop_index(op.f('ix_transactions_category_id'), table_name='transactions')
    op.drop_table('transactions')
    op.drop_index(op.f('ix_item_people_member_id'), table_name='item_people')
    op.drop_table('item_people')
    op.drop_index(op.f('ix_uploads_household_id'), table_name='uploads')
    op.drop_table('uploads')
    op.drop_index(op.f('ix_sessions_member_id'), table_name='sessions')
    op.drop_table('sessions')
    op.drop_index(op.f('ix_items_series_id'), table_name='items')
    op.drop_index('ix_items_household_id_date', table_name='items')
    op.drop_index(op.f('ix_items_household_id'), table_name='items')
    op.drop_index(op.f('ix_items_category_id'), table_name='items')
    op.drop_table('items')
    op.drop_index('uq_budget_amounts_category_id_from_month', table_name='budget_amounts', postgresql_nulls_not_distinct=True)
    op.drop_table('budget_amounts')
    op.drop_index(op.f('ix_outbox_events_type'), table_name='outbox_events')
    op.drop_index(op.f('ix_outbox_events_household_id'), table_name='outbox_events')
    op.drop_index(op.f('ix_outbox_events_dispatched_at'), table_name='outbox_events')
    op.drop_table('outbox_events')
    op.drop_index('uq_members_household_id_name', table_name='members')
    op.drop_index(op.f('ix_members_household_id'), table_name='members')
    op.drop_table('members')
    op.drop_index('uq_categories_household_id_name', table_name='categories')
    op.drop_index(op.f('ix_categories_household_id'), table_name='categories')
    op.drop_table('categories')
    op.drop_table('processed_events')
    op.drop_table('households')
    _drop_types(NEW_ENUMS)
    _first_schema().upgrade()
