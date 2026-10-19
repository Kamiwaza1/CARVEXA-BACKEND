"""SQL database wiring: the SQLAlchemy engine, session factory and declarative base that
every domain's ORM entities (in that domain's dao.py) inherit from.

Schema is created with `Base.metadata.create_all()` at startup (see main.py) rather than
migrations — fine for one table; if the schema starts changing after data exists, that's
the point to add Alembic instead of hand-rolling ALTERs.
"""
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Every domain's ORM entities (e.g. history/dao.py's EstimateHistoryRow) inherit this."""


def add_missing_columns(engine) -> None:
    """create_all() never alters an existing table, so columns added to an ORM entity after
    its table was first created are ALTERed in here. Only safe for nullable / defaulted
    columns — anything fancier is the point to adopt Alembic."""
    inspector = inspect(engine)
    for table in Base.metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        existing = {c["name"] for c in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in existing:
                continue
            ddl = f"ALTER TABLE {table.name} ADD COLUMN {column.name} {column.type.compile(engine.dialect)}"
            if column.server_default is not None:
                ddl += f" DEFAULT '{column.server_default.arg}'"
            with engine.begin() as conn:
                conn.execute(text(ddl))


def make_engine(database_url: str):
    # check_same_thread=False: SQLite-only, needed because FastAPI can serve one request's
    # dependency-injected session from a different thread than it was created on.
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args)


def make_session_factory(engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
