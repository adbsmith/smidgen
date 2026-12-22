"""AI apps that connect over MCP: the apps, their connections, tokens, and requests to connect

Revision: 0006
After: 0005
Created: 2026-12-22 10:30:00
"""
import sqlalchemy as sa
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('assistant_clients',
    sa.Column('id', sa.String(), nullable=False),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('redirect_uris', sa.JSON(), nullable=False),
    sa.Column('auth_method', sa.String(), nullable=False),
    sa.Column('secret_hash', sa.String(), nullable=True),
    sa.Column('website', sa.String(), nullable=True),
    sa.Column('described', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('checked_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('assistant_connections',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('client_id', sa.String(), nullable=True),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('can_change', sa.Boolean(), nullable=False),
    sa.Column('key_hash', sa.String(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('last_used_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['client_id'], ['assistant_clients.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('key_hash')
    )
    with op.batch_alter_table('assistant_connections', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_assistant_connections_client_id'), ['client_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_assistant_connections_user_id'), ['user_id'], unique=False)

    op.create_table('assistant_tokens',
    sa.Column('token_hash', sa.String(), nullable=False),
    sa.Column('connection_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(), nullable=False),
    sa.Column('expires_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['connection_id'], ['assistant_connections.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('token_hash')
    )
    with op.batch_alter_table('assistant_tokens', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_assistant_tokens_connection_id'), ['connection_id'], unique=False)

    op.create_table('assistant_requests',
    sa.Column('id', sa.String(), nullable=False),
    sa.Column('client_id', sa.String(), nullable=False),
    sa.Column('redirect_uri', sa.String(), nullable=False),
    sa.Column('state', sa.String(), nullable=True),
    sa.Column('code_challenge', sa.String(), nullable=False),
    sa.Column('resource', sa.String(), nullable=True),
    sa.Column('issuer', sa.String(), nullable=False),
    sa.Column('wants_changes', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('can_change', sa.Boolean(), nullable=False),
    sa.Column('code_hash', sa.String(), nullable=True),
    sa.Column('code_expires_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['client_id'], ['assistant_clients.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('code_hash')
    )


def downgrade() -> None:
    op.drop_table('assistant_requests')
    with op.batch_alter_table('assistant_tokens', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_assistant_tokens_connection_id'))
    op.drop_table('assistant_tokens')
    with op.batch_alter_table('assistant_connections', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_assistant_connections_user_id'))
        batch_op.drop_index(batch_op.f('ix_assistant_connections_client_id'))
    op.drop_table('assistant_connections')
    op.drop_table('assistant_clients')
