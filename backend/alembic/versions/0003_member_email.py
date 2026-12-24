"""Members sign in with an email that is unique across the server

Existing accounts keep working: their email stays empty, they sign in by name as
before, and the app asks them for an email.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-24
"""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('members', sa.Column('email', sa.String(length=254), nullable=True))
    op.create_index(
        'uq_members_email', 'members', ['email'], unique=True,
        postgresql_where=sa.text('removed_at IS NULL'), sqlite_where=sa.text('removed_at IS NULL'),
    )


def downgrade() -> None:
    op.drop_index('uq_members_email', table_name='members')
    op.drop_column('members', 'email')
