from sqlalchemy import inspect, select

from app import db
from app.models import Conversion


def test_schema_from_migrations():
    assert "conversion" in inspect(db.engine()).get_table_names()


def test_upgrade_idempotent():
    db.upgrade()  # повторный запуск (рестарт пода) ничего не ломает


def test_roundtrip():
    with db.session() as s:
        s.add(Conversion(request_id="r1", status=200, duration_ms=5, warnings=["a", "б"]))
        s.commit()
    with db.session() as s:
        row = s.scalars(select(Conversion)).one()
    assert row.warnings == ["a", "б"] and row.created_at is not None


def test_models_match_migrations():
    """Модель поменяли, а миграцию не сделали — тест падает."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    with db.engine().connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), db.Base.metadata)
    assert diff == []
