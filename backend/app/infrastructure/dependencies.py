import uuid
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.exceptions import DatabaseUnavailableError, ModelUnavailableError
from app.infrastructure.model_store import ModelArtifact
from app.infrastructure.session import get_session_id


def get_model_artifact(request: Request) -> ModelArtifact:
    """The artifact is loaded once at startup (see main.lifespan) and shared."""
    artifact = getattr(request.app.state, "artifact", None)
    if artifact is None:
        raise ModelUnavailableError("The price model is not loaded.")
    return artifact


def get_db_session(
    request: Request, session_id: Annotated[uuid.UUID, Depends(get_session_id)],
) -> Iterator[Session]:
    """One SQLAlchemy session per request, tagged with the caller's anonymous session id (which
    row-level security keys on); the factory is built once at startup (see main.lifespan) from
    settings.database_url. Raises if the database isn't available — use this for endpoints
    where the database IS the point (e.g. GET /history)."""
    session = _open_session(request, session_id)
    if session is None:
        raise DatabaseUnavailableError("The database is not available.")
    try:
        yield session
    finally:
        session.close()


def get_optional_db_session(
    request: Request, session_id: Annotated[uuid.UUID, Depends(get_session_id)],
) -> Iterator[Session | None]:
    """Same as get_db_session, but yields None instead of raising when the database isn't
    available. For call sites where the database is a side effect that must never break the
    main response (e.g. logging a pricing estimate to history)."""
    session = _open_session(request, session_id)
    try:
        yield session
    finally:
        if session is not None:
            session.close()


def _open_session(request: Request, session_id: uuid.UUID) -> Session | None:
    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is None:
        return None
    session = session_factory()
    session.info["session_id"] = session_id
    return session
