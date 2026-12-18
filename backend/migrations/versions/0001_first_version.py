"""The first version of every table

Revision: 0001
Created: 2026-12-18 10:47:07.206052
"""
import sqlalchemy as sa
from alembic import op

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('app_state',
    sa.Column('key', sa.String(), nullable=False),
    sa.Column('value', sa.JSON(), nullable=False),
    sa.PrimaryKeyConstraint('key')
    )
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(), nullable=False),
    sa.Column('password_hash', sa.String(), nullable=False),
    sa.Column('is_admin', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('username')
    )
    op.create_table('api_tokens',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('token_hash', sa.String(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('last_used_at', sa.DateTime(), nullable=True),
    sa.Column('last_summary', sa.String(), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash')
    )
    with op.batch_alter_table('api_tokens', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_api_tokens_user_id'), ['user_id'], unique=False)

    op.create_table('foods',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('source', sa.String(), nullable=False),
    sa.Column('source_ref', sa.String(), nullable=True),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('brand', sa.String(), nullable=True),
    sa.Column('category', sa.String(), nullable=True),
    sa.Column('aliases', sa.String(), nullable=True),
    sa.Column('barcode', sa.String(), nullable=True),
    sa.Column('base_unit', sa.String(), nullable=False),
    sa.Column('nutrients', sa.JSON(), nullable=False),
    sa.Column('incomplete', sa.JSON(), nullable=False),
    sa.Column('created_by', sa.Integer(), nullable=True),
    sa.Column('hidden', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("base_unit IN ('g', 'ml', 'serving')", name='base_unit_is_known'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('source', 'source_ref')
    )
    with op.batch_alter_table('foods', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_foods_barcode'), ['barcode'], unique=False)
        batch_op.create_index('ix_foods_source_hidden', ['source', 'hidden'], unique=False)

    op.create_table('health_samples',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('metric', sa.String(), nullable=False),
    sa.Column('external_id', sa.String(), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('start_at', sa.DateTime(), nullable=False),
    sa.Column('end_at', sa.DateTime(), nullable=False),
    sa.Column('value', sa.Double(), nullable=False),
    sa.Column('source', sa.String(), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'metric', 'external_id')
    )
    with op.batch_alter_table('health_samples', schema=None) as batch_op:
        batch_op.create_index('ix_health_samples_user_metric_day', ['user_id', 'metric', 'day'], unique=False)

    op.create_table('profiles',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('sex', sa.String(), nullable=True),
    sa.Column('birth_date', sa.Date(), nullable=True),
    sa.Column('height_cm', sa.Double(), nullable=True),
    sa.Column('weight_kg', sa.Double(), nullable=True),
    sa.Column('activity', sa.String(), nullable=False),
    sa.Column('goal', sa.String(), nullable=False),
    sa.Column('life_stage', sa.String(), nullable=False),
    sa.Column('protein_pct', sa.Double(), nullable=False),
    sa.Column('carbs_pct', sa.Double(), nullable=False),
    sa.Column('fat_pct', sa.Double(), nullable=False),
    sa.Column('units', sa.String(), nullable=False),
    sa.Column('timezone', sa.String(), nullable=False),
    sa.Column('use_phone_activity', sa.Boolean(), nullable=False),
    sa.Column('use_phone_weight', sa.Boolean(), nullable=False),
    sa.Column('welcomed', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id')
    )
    op.create_table('sessions',
    sa.Column('token_hash', sa.String(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('expires_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('token_hash')
    )
    with op.batch_alter_table('sessions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_sessions_user_id'), ['user_id'], unique=False)

    op.create_table('target_overrides',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('nutrient', sa.String(), nullable=False),
    sa.Column('target', sa.Double(), nullable=True),
    sa.Column('upper_limit', sa.Double(), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'nutrient')
    )
    op.create_table('workouts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('external_id', sa.String(), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('start_at', sa.DateTime(), nullable=False),
    sa.Column('end_at', sa.DateTime(), nullable=False),
    sa.Column('energy_kcal', sa.Double(), nullable=True),
    sa.Column('distance_m', sa.Double(), nullable=True),
    sa.Column('source', sa.String(), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'external_id')
    )
    with op.batch_alter_table('workouts', schema=None) as batch_op:
        batch_op.create_index('ix_workouts_user_day', ['user_id', 'day'], unique=False)

    op.create_table('diary_entries',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('meal', sa.String(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('food_id', sa.Integer(), nullable=True),
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('brand', sa.String(), nullable=True),
    sa.Column('amount', sa.Double(), nullable=False),
    sa.Column('unit', sa.String(), nullable=False),
    sa.Column('unit_grams', sa.Double(), nullable=False),
    sa.Column('base_unit', sa.String(), nullable=False),
    sa.Column('nutrients', sa.JSON(), nullable=False),
    sa.Column('incomplete', sa.JSON(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['food_id'], ['foods.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('diary_entries', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_diary_entries_food_id'), ['food_id'], unique=False)
        batch_op.create_index('ix_diary_entries_user_day', ['user_id', 'day'], unique=False)

    op.create_table('mealie_matches',
    sa.Column('name', sa.String(), nullable=False),
    sa.Column('food_id', sa.Integer(), nullable=False),
    sa.Column('unit_grams', sa.JSON(), nullable=False),
    sa.ForeignKeyConstraint(['food_id'], ['foods.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('name')
    )
    op.create_table('recipes',
    sa.Column('food_id', sa.Integer(), nullable=False),
    sa.Column('servings', sa.Double(), nullable=False),
    sa.Column('cooked_weight_g', sa.Double(), nullable=True),
    sa.Column('notes', sa.String(), nullable=True),
    sa.Column('mealie_id', sa.String(), nullable=True),
    sa.Column('mealie_slug', sa.String(), nullable=True),
    sa.Column('mealie_updated_at', sa.String(), nullable=True),
    sa.Column('from_label', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['food_id'], ['foods.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('food_id')
    )
    with op.batch_alter_table('recipes', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_recipes_mealie_id'), ['mealie_id'], unique=False)

    op.create_table('servings',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('food_id', sa.Integer(), nullable=False),
    sa.Column('label', sa.String(), nullable=False),
    sa.Column('grams', sa.Double(), nullable=False),
    sa.Column('default_amount', sa.Double(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['food_id'], ['foods.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('servings', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_servings_food_id'), ['food_id'], unique=False)

    op.create_table('recipe_ingredients',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('recipe_id', sa.Integer(), nullable=False),
    sa.Column('food_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('amount', sa.Double(), nullable=False),
    sa.Column('unit', sa.String(), nullable=False),
    sa.Column('unit_grams', sa.Double(), nullable=False),
    sa.Column('original_text', sa.String(), nullable=True),
    sa.ForeignKeyConstraint(['food_id'], ['foods.id'], ),
    sa.ForeignKeyConstraint(['recipe_id'], ['recipes.food_id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('recipe_ingredients', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_recipe_ingredients_food_id'), ['food_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_recipe_ingredients_recipe_id'), ['recipe_id'], unique=False)


    # Full-text search over foods. It reads its text from the foods table, and
    # the triggers keep it up to date. If a later migration rebuilds the foods
    # table (batch_alter_table does that), it has to make these triggers again.
    op.execute("""
        CREATE VIRTUAL TABLE foods_fts USING fts5(
            name, brand, aliases, category,
            content='foods', content_rowid='id',
            tokenize='porter unicode61 remove_diacritics 2', prefix='2 3'
        )
    """)
    op.execute("""
        CREATE TRIGGER foods_fts_insert AFTER INSERT ON foods BEGIN
            INSERT INTO foods_fts (rowid, name, brand, aliases, category)
            VALUES (new.id, new.name, new.brand, new.aliases, new.category);
        END
    """)
    op.execute("""
        CREATE TRIGGER foods_fts_delete AFTER DELETE ON foods BEGIN
            INSERT INTO foods_fts (foods_fts, rowid, name, brand, aliases, category)
            VALUES ('delete', old.id, old.name, old.brand, old.aliases, old.category);
        END
    """)
    op.execute("""
        CREATE TRIGGER foods_fts_update AFTER UPDATE OF name, brand, aliases, category ON foods BEGIN
            INSERT INTO foods_fts (foods_fts, rowid, name, brand, aliases, category)
            VALUES ('delete', old.id, old.name, old.brand, old.aliases, old.category);
            INSERT INTO foods_fts (rowid, name, brand, aliases, category)
            VALUES (new.id, new.name, new.brand, new.aliases, new.category);
        END
    """)


def downgrade() -> None:
    for trigger in ("foods_fts_insert", "foods_fts_delete", "foods_fts_update"):
        op.execute(f"DROP TRIGGER {trigger}")
    op.execute("DROP TABLE foods_fts")
    with op.batch_alter_table('recipe_ingredients', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_recipe_ingredients_recipe_id'))
        batch_op.drop_index(batch_op.f('ix_recipe_ingredients_food_id'))

    op.drop_table('recipe_ingredients')
    with op.batch_alter_table('servings', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_servings_food_id'))

    op.drop_table('servings')
    with op.batch_alter_table('recipes', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_recipes_mealie_id'))

    op.drop_table('recipes')
    op.drop_table('mealie_matches')
    with op.batch_alter_table('diary_entries', schema=None) as batch_op:
        batch_op.drop_index('ix_diary_entries_user_day')
        batch_op.drop_index(batch_op.f('ix_diary_entries_food_id'))

    op.drop_table('diary_entries')
    with op.batch_alter_table('workouts', schema=None) as batch_op:
        batch_op.drop_index('ix_workouts_user_day')

    op.drop_table('workouts')
    op.drop_table('target_overrides')
    with op.batch_alter_table('sessions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_sessions_user_id'))

    op.drop_table('sessions')
    op.drop_table('profiles')
    with op.batch_alter_table('health_samples', schema=None) as batch_op:
        batch_op.drop_index('ix_health_samples_user_metric_day')

    op.drop_table('health_samples')
    with op.batch_alter_table('foods', schema=None) as batch_op:
        batch_op.drop_index('ix_foods_source_hidden')
        batch_op.drop_index(batch_op.f('ix_foods_barcode'))

    op.drop_table('foods')
    with op.batch_alter_table('api_tokens', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_api_tokens_user_id'))

    op.drop_table('api_tokens')
    op.drop_table('users')
    op.drop_table('app_state')
