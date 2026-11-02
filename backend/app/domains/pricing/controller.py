"""HTTP layer for pricing. Only place that touches both DTOs and the mapper."""
import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.dto import ErrorResponse
from app.domains.history.dao import HistoryRepository
from app.domains.history.service import HistoryService
from app.domains.pricing.dao import PricingRepository
from app.domains.pricing.dto import CarSpecRequest, PriceEstimateResponse
from app.domains.pricing.mapper import to_domain, to_response
from app.domains.pricing.service import PricingService
from app.infrastructure.dependencies import get_model_artifact, get_optional_db_session
from app.infrastructure.model_store import ModelArtifact
from app.infrastructure.session import get_session_id

logger = logging.getLogger("carprice")

router = APIRouter(prefix="/pricing", tags=["pricing"])


def get_pricing_repository(
    artifact: Annotated[ModelArtifact, Depends(get_model_artifact)],
) -> PricingRepository:
    return PricingRepository(artifact)


def get_pricing_service(
    repository: Annotated[PricingRepository, Depends(get_pricing_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PricingService:
    return PricingService(repository, settings.price_range_pct)


def get_optional_history_service(
    session: Annotated[Session | None, Depends(get_optional_db_session)],
    session_id: Annotated[uuid.UUID, Depends(get_session_id)],
) -> HistoryService | None:
    """None when the database isn't configured/reachable — estimate_price treats that as
    "don't log this one" rather than as a reason to fail the actual price estimate."""
    return HistoryService(HistoryRepository(session, session_id)) if session is not None else None


@router.post(
    "/estimate",
    response_model=PriceEstimateResponse,
    summary="Estimate the asking price of a used car",
    responses={503: {"model": ErrorResponse, "description": "Model not loaded"}},
)
def estimate_price(
    body: CarSpecRequest,
    service: Annotated[PricingService, Depends(get_pricing_service)],
    history: Annotated[HistoryService | None, Depends(get_optional_history_service)],
) -> PriceEstimateResponse:
    # sync endpoint on purpose: prediction is CPU-bound, so FastAPI runs it in its threadpool
    spec = to_domain(body)
    estimate = service.estimate(spec)

    # Best-effort: a missing/failing database must never take down the actual estimate.
    if history is not None:
        try:
            history.record(spec, estimate)
        except Exception:
            logger.exception("Failed to record estimate in history")

    return to_response(estimate)
