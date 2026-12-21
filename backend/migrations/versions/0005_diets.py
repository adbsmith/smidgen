"""What someone doesn't eat: their diet, allergies, and other foods

Revision: 0005
After: 0004
Created: 2026-12-21 13:40:00
"""
import sqlalchemy as sa
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('profiles', sa.Column('diet', sa.String(), server_default='everything', nullable=False))
    op.add_column('profiles', sa.Column('avoid', sa.JSON(), server_default='[]', nullable=False))
    op.add_column('profiles', sa.Column('avoid_words', sa.JSON(), server_default='[]', nullable=False))


def downgrade() -> None:
    with op.batch_alter_table('profiles') as batch:
        batch.drop_column('avoid_words')
        batch.drop_column('avoid')
        batch.drop_column('diet')
