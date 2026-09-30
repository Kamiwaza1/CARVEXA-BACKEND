from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.domains.history.dao import HistoryRepository
from app.domains.history.dto import HistoryListResponse
from app.domains.history.mapper import to_list_response
from app.domains.history.service import HistoryService
from app.infrastructure.dependencies import get_db_session

router = APIRouter(prefix="/history", tags=["history"])


def get_history_repository(session: Annotated[Session, Depends(get_db_session)]) -> HistoryRepository:
    return HistoryRepository(session)


def get_history_service(
    repository: Annotated[HistoryRepository, Depends(get_history_repository)],
) -> HistoryService:
    return HistoryService(repository)


@router.get(
    "",
    response_model=HistoryListResponse,
    summary="Past price estimates, most recent first",
)
def list_history(
    service: Annotated[HistoryService, Depends(get_history_service)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> HistoryListResponse:
    return to_list_response(service.recent(limit))
