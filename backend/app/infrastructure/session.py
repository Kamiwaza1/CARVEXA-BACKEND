"""Anonymous per-browser session id.

No login: the first request from a browser gets a random UUID in an HttpOnly cookie, and every
later request carries it back. It is the key that scopes a visitor's history to themselves.
It is not authentication — clearing cookies starts a fresh, empty history — but it is
unguessable (122 random bits), so one visitor cannot name another's rows.
"""
import uuid
from typing import Annotated

from fastapi import Depends, Request, Response

from app.core.config import Settings, get_settings


def get_session_id(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> uuid.UUID:
    """The caller's session id; issues a new one (and sets the cookie) if the request has none
    or carries something that isn't a UUID. FastAPI caches this per request, so every
    dependency that needs the id sees the same value and the cookie is set at most once."""
    raw = request.cookies.get(settings.session_cookie_name)
    if raw:
        try:
            return uuid.UUID(raw)
        except ValueError:
            pass  # tampered/garbage cookie: fall through and issue a fresh id

    session_id = uuid.uuid4()
    response.set_cookie(
        settings.session_cookie_name,
        str(session_id),
        max_age=settings.session_cookie_max_age,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
    )
    return session_id
