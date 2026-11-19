"""БД: журнал, токены, промпты. URL — DATABASE_URL (sqlite локально, Postgres в кластере)."""

from functools import cache
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app import settings

MIGRATIONS = Path(__file__).parent / "migrations"


class Base(DeclarativeBase):
    pass


@cache
def _engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        engine = create_engine(url, connect_args={"check_same_thread": False})

        @event.listens_for(engine, "connect")
        def _pragmas(conn, _):
            cur = conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")  # чтение админки не блокирует запись журнала
            cur.execute("PRAGMA busy_timeout=5000")
            cur.close()

        return engine
    return create_engine(url, pool_pre_ping=True)


def engine() -> Engine:
    return _engine(settings.DATABASE_URL)


class LazySession(Session):
    """Сессия, которая берёт движок по текущему DATABASE_URL в момент создания.

    Нужна админке: sqladmin получает фабрику сессий при старте, а тесты меняют БД на лету.
    """

    def __init__(self, **kw):
        kw["bind"] = engine()
        super().__init__(**kw)


SessionMaker = sessionmaker(class_=LazySession, expire_on_commit=False)


def session() -> Session:
    return SessionMaker()


def upgrade() -> None:
    """Миграции до последней версии (alembic upgrade head) без alembic.ini."""
    from alembic import command
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    cfg.attributes["engine"] = engine()
    command.upgrade(cfg, "head")

    from app.prompts import seed

    seed()  # первая версия промпта из файла, если в БД пусто


if __name__ == "__main__":  # python -m app.db — из entrypoint.sh
    upgrade()
