"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Create Date: ${create_date}
"""
from alembic import op
import sqlalchemy as sa
${imports if imports else ""}

revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}
branch_labels = ${repr(branch_labels)}
depends_on = ${repr(depends_on)}


def upgrade() -> None:
    ${upgrades if upgrades else "pass"}
    # For each new household-scoped table, enable row-level security:
    # op.execute("ALTER TABLE <t> ENABLE ROW LEVEL SECURITY")
    # op.execute("CREATE POLICY tenant ON <t> USING "
    #            "(household_id = current_setting('app.household_id')::uuid)")


def downgrade() -> None:
    ${downgrades if downgrades else "pass"}
