from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.exceptions import DatabaseUnavailableError, ModelUnavailableError
from app.infrastructure.model_store import ModelArtifact


def get_model_artifact(request: Request) -> ModelArtifact:
    """The artifact is loaded once at startup (see main.lifespan) and shared."""
    artifact = getattr(request.app.state, "artifact", None)
    if artifact is None:
        raise ModelUnavailableError("The price model is not loaded.")
    return artifact


def get_db_session(request: Request) -> Iterator[Session]:
    """One SQLAlchemy session per request; the factory is built once at startup (see
    main.lifespan) from settings.database_url. Raises if the database isn't available —
    use this for endpoints where the database IS the point (e.g. GET /history)."""
    session = _open_session(request)
    if session is None:
        raise DatabaseUnavailableError("The database is not available.")
    try:
        yield session
    finally:
        session.close()


def get_optional_db_session(request: Request) -> Iterator[Session | None]:
    """Same as get_db_session, but yields None instead of raising when the database isn't
    available. For call sites where the database is a side effect that must never break the
    main response (e.g. logging a pricing estimate to history)."""
    session = _open_session(request)
    try:
        yield session
    finally:
        if session is not None:
            session.close()


def _open_session(request: Request) -> Session | None:
    session_factory = getattr(request.app.state, "session_factory", None)
    return session_factory() if session_factory is not None else None
