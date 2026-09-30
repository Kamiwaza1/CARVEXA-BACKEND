from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dto import ErrorResponse
from app.domains.catalog.dao import CatalogRepository
from app.domains.catalog.dto import CatalogResponse
from app.domains.catalog.mapper import to_response
from app.domains.catalog.service import CatalogService
from app.infrastructure.dependencies import get_model_artifact
from app.infrastructure.model_store import ModelArtifact

router = APIRouter(prefix="/catalog", tags=["catalog"])


def get_catalog_repository(
    artifact: Annotated[ModelArtifact, Depends(get_model_artifact)],
) -> CatalogRepository:
    return CatalogRepository(artifact)


def get_catalog_service(
    repository: Annotated[CatalogRepository, Depends(get_catalog_repository)],
) -> CatalogService:
    return CatalogService(repository)


@router.get(
    "",
    response_model=CatalogResponse,
    summary="Brands, models and enum values the estimator accepts",
    responses={503: {"model": ErrorResponse, "description": "Model not loaded"}},
)
def get_catalog(service: Annotated[CatalogService, Depends(get_catalog_service)]) -> CatalogResponse:
    return to_response(service.get_catalog())
