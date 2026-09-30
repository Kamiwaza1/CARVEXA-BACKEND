"""Health has no domain/service/dao layer: it has no business logic of its own, just an
app.state read, so those layers would be empty ceremony here."""
from fastapi import APIRouter, Request

from app.domains.health.dto import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    artifact = getattr(request.app.state, "artifact", None)
    return HealthResponse(
        status="ok" if artifact else "degraded",
        model_loaded=artifact is not None,
        model_version=artifact.version if artifact else None,
    )
