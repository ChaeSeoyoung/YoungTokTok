from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from login_app.api.deps import CurrentAuth, get_current_auth
from login_app.db.session import get_db
from login_app.schemas.pronunciation import PronunciationResultCreate, PronunciationResultResponse
from login_app.services.auth_service import ResourceNotFoundError
from login_app.services.pronunciation_service import (
    create_pronunciation_result,
    list_pronunciation_results,
)

router = APIRouter(prefix="/api/login/pronunciation-results", tags=["pronunciation-results"])


@router.post("", response_model=PronunciationResultResponse, status_code=status.HTTP_201_CREATED)
async def create_result(
    request: PronunciationResultCreate,
    auth: CurrentAuth = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db),
) -> PronunciationResultResponse:
    try:
        return await create_pronunciation_result(session, auth.user.id, request)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("", response_model=list[PronunciationResultResponse])
async def list_results(
    child_profile_id: UUID | None = Query(default=None),
    auth: CurrentAuth = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db),
) -> list[PronunciationResultResponse]:
    try:
        return await list_pronunciation_results(session, auth.user.id, child_profile_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
