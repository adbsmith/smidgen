"""Let the iPhone app's key read the diary

Revision: 0002
After: 0001
Created: 2026-12-18 18:55:00
"""
import sqlalchemy as sa
from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Keys made before this can still only send
    op.add_column('api_tokens', sa.Column('reads_diary', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column('api_tokens', 'reads_diary')
