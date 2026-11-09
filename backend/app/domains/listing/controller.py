"""HTTP layer for listing evaluation. Reuses pricing's own service (via its DI provider)
instead of re-deriving a price some other way — the listing verdict is only meaningful if
it's judged against the exact same model the rest of the app uses."""
import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.core.dto import ErrorResponse
from app.domains.history.controller import get_history_service
from app.domains.history.service import HistoryService
from app.domains.listing.dao import ListingRepository
from app.domains.listing.dto import ListingEvaluateRequest, ListingEvaluationResponse
from app.domains.listing.mapper import to_response
from app.domains.listing.service import ListingEvaluationService
from app.domains.pricing.controller import get_optional_history_service, get_pricing_service
from app.domains.pricing.service import PricingService

logger = logging.getLogger("carprice")

router = APIRouter(prefix="/listing", tags=["listing"])


def get_listing_repository() -> ListingRepository:
    return ListingRepository()


def get_listing_service(
    repository: Annotated[ListingRepository, Depends(get_listing_repository)],
    pricing: Annotated[PricingService, Depends(get_pricing_service)],
) -> ListingEvaluationService:
    return ListingEvaluationService(repository, pricing)


@router.post(
    "/evaluate",
    response_model=ListingEvaluationResponse,
    summary="Fetch a Marktplaats/AutoScout24 listing and judge its asking price",
    responses={
        422: {"model": ErrorResponse, "description": "Couldn't fetch or parse the listing"},
        503: {"model": ErrorResponse, "description": "Model not loaded"},
    },
)
def evaluate_listing(
    body: ListingEvaluateRequest,
    service: Annotated[ListingEvaluationService, Depends(get_listing_service)],
    history: Annotated[HistoryService | None, Depends(get_optional_history_service)],
) -> ListingEvaluationResponse:
    evaluation = service.evaluate(body.url)
    response = to_response(evaluation)

    # Best-effort, same as pricing/estimate: history must never break the actual check. If it
    # fails, result_id stays null and the frontend shows the result without a shareable page.
    if history is not None:
        try:
            entry = history.record_listing(evaluation, response.model_dump(mode="json", exclude={"result_id"}))
            response.result_id = entry.result_id
        except Exception:
            logger.exception("Failed to record listing check in history")

    return response


@router.get(
    "/results/{result_id}",
    response_model=ListingEvaluationResponse,
    summary="Reopen a past listing check (only your own)",
    responses={
        404: {"model": ErrorResponse, "description": "No such result for this browser"},
        503: {"model": ErrorResponse, "description": "Database unavailable"},
    },
)
def get_listing_result(
    result_id: Annotated[uuid.UUID, Path()],
    history: Annotated[HistoryService, Depends(get_history_service)],
) -> ListingEvaluationResponse:
    snapshot = history.get_listing_result(result_id)
    return ListingEvaluationResponse.model_validate({**snapshot, "result_id": result_id})
