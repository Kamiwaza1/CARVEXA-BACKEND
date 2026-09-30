"""SQL database wiring: the SQLAlchemy engine, session factory and declarative base that
every domain's ORM entities (in that domain's dao.py) inherit from.

Schema is created with `Base.metadata.create_all()` at startup (see main.py) rather than
migrations — fine for one table; if the schema starts changing after data exists, that's
the point to add Alembic instead of hand-rolling ALTERs.
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Every domain's ORM entities (e.g. history/dao.py's EstimateHistoryRow) inherit this."""


def make_engine(database_url: str):
    # check_same_thread=False: SQLite-only, needed because FastAPI can serve one request's
    # dependency-injected session from a different thread than it was created on.
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args)


def make_session_factory(engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
