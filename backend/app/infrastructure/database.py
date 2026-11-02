"""SQL database wiring: the SQLAlchemy engine, session factory and declarative base that
every domain's ORM entities (in that domain's dao.py) inherit from.

Schema is created with `Base.metadata.create_all()` at startup (see main.py) rather than
migrations — fine for one table; if the schema starts changing after data exists, that's
the point to add Alembic instead of hand-rolling ALTERs.
"""
import logging

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

logger = logging.getLogger("carprice")

# Postgres custom setting that carries the caller's session id into row-level-security
# policies. Set at the start of every transaction (see make_session_factory).
RLS_SETTING = "app.session_id"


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
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    if engine.dialect.name == "postgresql":
        # Row-level security reads `app.session_id`. `set_config(..., true)` scopes it to the
        # current transaction, so it can't leak to the next request that reuses this pooled
        # connection, and it is re-applied after every commit() because each commit ends the
        # transaction. The id comes from `session.info["session_id"]` (see get_db_session).
        @event.listens_for(factory, "after_begin")
        def _apply_session_id(session, _transaction, connection) -> None:
            session_id = session.info.get("session_id")
            connection.execute(
                text("SELECT set_config(:name, :value, true)"),
                {"name": RLS_SETTING, "value": str(session_id) if session_id else ""},
            )

    return factory


def enable_session_rls(engine, table: str, column: str = "session_id") -> None:
    """Postgres only: make the database itself hide rows whose `column` isn't the caller's
    session id, so a query that forgets its `WHERE` still can't leak another visitor's data.
    Idempotent — safe to run on every startup.

    Fails closed: with no session id set, nothing is visible or writable. Note that RLS never
    applies to superusers or roles with BYPASSRLS, so the app must connect as an ordinary role
    (a warning is logged if it doesn't). The repository also filters by session id itself, so
    isolation holds either way; RLS is the second lock."""
    if engine.dialect.name != "postgresql":
        return

    condition = f"{column} = NULLIF(current_setting('{RLS_SETTING}', true), '')::uuid"
    with engine.begin() as conn:
        conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{table}_{column} ON {table} ({column})"))
        conn.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        # FORCE: the table owner is subject to the policy too (the app usually owns its tables)
        conn.execute(text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
        conn.execute(text(f"DROP POLICY IF EXISTS own_rows ON {table}"))
        conn.execute(text(
            f"CREATE POLICY own_rows ON {table} USING ({condition}) WITH CHECK ({condition})"
        ))
        bypasses = conn.execute(text(
            "SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user"
        )).scalar()
    if bypasses:
        logger.warning(
            "Row-level security on %s is NOT enforced: the database role is a superuser or has "
            "BYPASSRLS. Connect as an ordinary role (see db/init/01-app-role.sql). Only the "
            "application-level session filter is protecting visitors' data.", table,
        )
