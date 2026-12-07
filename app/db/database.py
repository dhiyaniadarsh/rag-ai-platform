from pathlib import Path
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import settings


class Base(DeclarativeBase):
    """Base SQLAlchemy ORM class."""


def _configure_sqlite_connection(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA busy_timeout=5000;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
    finally:
        cursor.close()


def _build_engine(database_url: str | None = None):
    url = database_url or settings.DATABASE_URL
    connect_args = {}
    kwargs = {"future": True}
    is_sqlite = url.startswith("sqlite")
    if is_sqlite:
        connect_args["check_same_thread"] = False
        kwargs["poolclass"] = NullPool
        if url.startswith("sqlite:///"):
            db_path = Path(url.removeprefix("sqlite:///"))
            if not db_path.is_absolute():
                db_path = settings.BASE_DIR / db_path
            db_path.parent.mkdir(parents=True, exist_ok=True)
            url = f"sqlite:///{db_path.as_posix()}"
    engine = create_engine(url, connect_args=connect_args, **kwargs)
    if is_sqlite:
        event.listen(engine, "connect", _configure_sqlite_connection)
    return engine


_engines: dict[str, object] = {}
_session_factories: dict[str, sessionmaker] = {}


def get_engine(database_url: str | None = None):
    url = database_url or settings.DATABASE_URL
    if url not in _engines:
        _engines[url] = _build_engine(url)
    return _engines[url]


def get_session_factory(database_url: str | None = None) -> sessionmaker:
    url = database_url or settings.DATABASE_URL
    if url not in _session_factories:
        engine = get_engine(url)
        _session_factories[url] = sessionmaker(
            bind=engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _session_factories[url]


def init_db(database_url: str | None = None) -> sessionmaker:
    engine = get_engine(database_url)
    Base.metadata.create_all(bind=engine)
    if str(engine.url).startswith("sqlite"):
        with engine.begin() as conn:
            cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(documents)")).fetchall()
            }
            if cols and "file_type" not in cols:
                conn.execute(
                    text(
                        "ALTER TABLE documents ADD COLUMN file_type VARCHAR(16) NOT NULL DEFAULT 'pdf'"
                    )
                )
    return get_session_factory(database_url)
