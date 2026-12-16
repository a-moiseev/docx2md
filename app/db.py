"""DB: journal, tokens, prompts. URL from DATABASE_URL (sqlite locally, Postgres in a cluster)."""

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
            cur.execute("PRAGMA journal_mode=WAL")  # admin reads do not block journal writes
            cur.execute("PRAGMA busy_timeout=5000")
            cur.close()

        return engine
    return create_engine(url, pool_pre_ping=True)


def engine() -> Engine:
    return _engine(settings.DATABASE_URL)


class LazySession(Session):
    """A session that picks the engine for the current DATABASE_URL when created.

    Needed by the admin: sqladmin gets the session factory at startup, tests swap the DB on the fly.
    """

    def __init__(self, **kw):
        kw["bind"] = engine()
        super().__init__(**kw)


SessionMaker = sessionmaker(class_=LazySession, expire_on_commit=False)


def session() -> Session:
    return SessionMaker()


def upgrade() -> None:
    """Migrate to the latest revision (alembic upgrade head) without alembic.ini."""
    from alembic import command
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    cfg.attributes["engine"] = engine()
    command.upgrade(cfg, "head")

    from app.prompts import seed

    seed()  # the first prompt version from a file if the DB is empty


if __name__ == "__main__":  # python -m app.db, from entrypoint.sh
    upgrade()
