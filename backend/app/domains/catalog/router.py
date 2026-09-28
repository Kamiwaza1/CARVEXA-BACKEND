from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.schemas import ErrorResponse
from app.domains.catalog.schemas import CatalogResponse
from app.domains.catalog.service import CatalogService
from app.infrastructure.dependencies import get_model_artifact
from app.infrastructure.model_store import ModelArtifact

router = APIRouter(prefix="/catalog", tags=["catalog"])


def get_catalog_service(
    artifact: Annotated[ModelArtifact, Depends(get_model_artifact)],
) -> CatalogService:
    return CatalogService(artifact)


@router.get(
    "",
    response_model=CatalogResponse,
    summary="Brands, models and enum values the estimator accepts",
    responses={503: {"model": ErrorResponse, "description": "Model not loaded"}},
)
def get_catalog(service: Annotated[CatalogService, Depends(get_catalog_service)]) -> CatalogResponse:
    return CatalogResponse.from_domain(service.get_catalog())
