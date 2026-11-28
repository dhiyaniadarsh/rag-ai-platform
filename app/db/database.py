from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import settings


class Base(DeclarativeBase):
    """Base SQLAlchemy ORM class."""


def _build_engine(database_url: str | None = None):
    url = database_url or settings.DATABASE_URL
    connect_args = {}
    kwargs = {"future": True}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        kwargs["poolclass"] = NullPool
        if url.startswith("sqlite:///"):
            db_path = Path(url.removeprefix("sqlite:///"))
            if not db_path.is_absolute():
                db_path = settings.BASE_DIR / db_path
            db_path.parent.mkdir(parents=True, exist_ok=True)
            url = f"sqlite:///{db_path.as_posix()}"
    return create_engine(url, connect_args=connect_args, **kwargs)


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
    return get_session_factory(database_url)
