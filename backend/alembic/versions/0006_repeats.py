"""Say how an item repeats, and which Google repeat an import belongs to

Both start empty. The worker fills them in for items already imported at its next round.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-25
"""

from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('items', sa.Column('repeats', sa.String(length=120), nullable=True))
    op.add_column('google_imports', sa.Column('series_id', sa.Uuid(), nullable=True))


def downgrade() -> None:
    op.drop_column('google_imports', 'series_id')
    op.drop_column('items', 'repeats')
