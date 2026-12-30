"""Use the same URL, driver and SQLite foreign keys as the application."""

from alembic import context
from app import catalog_models, models  # noqa: F401 — register all ORM tables
from app.db import Base, engine


def migrate() -> None:
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(
        url=engine.url,
        target_metadata=Base.metadata,
        literal_binds=True,
    )
    migrate()
else:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        migrate()
