from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    model_loaded: bool
    model_version: str | None = None


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    artifact = getattr(request.app.state, "artifact", None)
    return HealthResponse(
        status="ok" if artifact else "degraded",
        model_loaded=artifact is not None,
        model_version=artifact.version if artifact else None,
    )
