from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.core.schemas import ErrorResponse
from app.domains.pricing.schemas import CarSpecRequest, PriceEstimateResponse
from app.domains.pricing.service import PricingService
from app.infrastructure.dependencies import get_model_artifact
from app.infrastructure.model_store import ModelArtifact

router = APIRouter(prefix="/pricing", tags=["pricing"])


def get_pricing_service(
    artifact: Annotated[ModelArtifact, Depends(get_model_artifact)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PricingService:
    return PricingService(artifact, settings.price_range_pct)


@router.post(
    "/estimate",
    response_model=PriceEstimateResponse,
    summary="Estimate the asking price of a used car",
    responses={503: {"model": ErrorResponse, "description": "Model not loaded"}},
)
def estimate_price(
    body: CarSpecRequest,
    service: Annotated[PricingService, Depends(get_pricing_service)],
) -> PriceEstimateResponse:
    # sync endpoint on purpose: prediction is CPU-bound, so FastAPI runs it in its threadpool
    return PriceEstimateResponse.from_domain(service.estimate(body.to_domain()))
