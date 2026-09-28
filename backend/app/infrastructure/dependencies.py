from fastapi import Request

from app.core.exceptions import ModelUnavailableError
from app.infrastructure.model_store import ModelArtifact


def get_model_artifact(request: Request) -> ModelArtifact:
    """The artifact is loaded once at startup (see main.lifespan) and shared."""
    artifact = getattr(request.app.state, "artifact", None)
    if artifact is None:
        raise ModelUnavailableError("The price model is not loaded.")
    return artifact
