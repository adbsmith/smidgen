"""Scanned products that someone has gone over

Revision: 0004
After: 0003
Created: 2026-12-19 15:50:00
"""
import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Without batch_alter_table, which would rebuild the table and lose the triggers on it
    op.add_column('foods', sa.Column('checked', sa.Boolean(), server_default=sa.false(), nullable=False))
    # Nothing but a person changes a scanned product after it's been added
    op.execute("""
        UPDATE foods SET checked = 1
        WHERE source IN ('openfoodfacts', 'usda_branded') AND julianday(updated_at) - julianday(created_at) > 1.0 / 86400
    """)


def downgrade() -> None:
    op.drop_column('foods', 'checked')
