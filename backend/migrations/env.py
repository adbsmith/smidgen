"""Runs the migrations with the connection app/db.py passes in."""
from alembic import context

from app import models  # noqa: F401  (registers the tables)
from app.db import Base, engine


def ignore_search_index(_obj, name, type_, _reflected, _compare_to):
    # The full-text index and its internal tables are made by hand in a migration
    return not (type_ == "table" and name and name.startswith("foods_fts"))


def run(connection):
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_as_batch=True,  # SQLite can't change most columns in place
        include_object=ignore_search_index,
    )
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is not None:
    run(connection)
else:
    with engine.begin() as connection:
        run(connection)
