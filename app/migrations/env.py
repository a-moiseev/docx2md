from alembic import context

from app import db, models  # noqa: F401 — registers models in Base.metadata

config = context.config
connectable = config.attributes.get("engine") or db.engine()

with connectable.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=db.Base.metadata,
        render_as_batch=connection.dialect.name == "sqlite",  # ALTER in sqlite
    )
    with context.begin_transaction():
        context.run_migrations()
    connection.commit()
