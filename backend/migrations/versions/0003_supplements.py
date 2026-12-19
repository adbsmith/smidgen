"""Foods that are supplements

Revision: 0003
After: 0002
Created: 2026-12-19 12:50:00
"""
import sqlalchemy as sa
from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Without batch_alter_table, which would rebuild the table and lose the triggers on it
    op.add_column('foods', sa.Column('supplement', sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade() -> None:
    op.drop_column('foods', 'supplement')
