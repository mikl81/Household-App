"""Google Calendar: connected accounts, their calendars and a copy of the shown events

New tables only. 0003 is the email sign-in change on its own branch; once that is on main,
down_revision here becomes '0003'.

Revision ID: 0004
Revises: 0002
Create Date: 2026-12-24 23:09:03.832637
"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('google_accounts',
    sa.Column('member_id', sa.Uuid(), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('refresh_token', sa.Text(), nullable=False),
    sa.Column('needs_reconnect', sa.Boolean(), nullable=False),
    sa.Column('synced_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('household_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], name=op.f('fk_google_accounts_household_id_households'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['member_id'], ['members.id'], name=op.f('fk_google_accounts_member_id_members'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_google_accounts'))
    )
    op.create_index(op.f('ix_google_accounts_household_id'), 'google_accounts', ['household_id'], unique=False)
    op.create_index('uq_google_accounts_member_id_email', 'google_accounts', ['member_id', 'email'], unique=True)
    op.create_table('google_calendars',
    sa.Column('account_id', sa.Uuid(), nullable=False),
    sa.Column('google_id', sa.String(length=1024), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('color', sa.String(length=40), nullable=True),
    sa.Column('is_primary', sa.Boolean(), nullable=False),
    sa.Column('shown', sa.Boolean(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['google_accounts.id'], name=op.f('fk_google_calendars_account_id_google_accounts'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_google_calendars'))
    )
    op.create_index('uq_google_calendars_account_id_google_id', 'google_calendars', ['account_id', 'google_id'], unique=True)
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


def downgrade() -> None:
    op.drop_index('uq_google_events_calendar_id_google_id', table_name='google_events')
    op.drop_index('ix_google_events_household_id_starts_on', table_name='google_events')
    op.drop_index(op.f('ix_google_events_household_id'), table_name='google_events')
    op.drop_table('google_events')
    op.drop_index('uq_google_calendars_account_id_google_id', table_name='google_calendars')
    op.drop_table('google_calendars')
    op.drop_index('uq_google_accounts_member_id_email', table_name='google_accounts')
    op.drop_index(op.f('ix_google_accounts_household_id'), table_name='google_accounts')
    op.drop_table('google_accounts')
