from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from login_app.models.auth import ChildProfile
from login_app.models.pronunciation import PronunciationResult
from login_app.schemas.pronunciation import PronunciationResultCreate
from login_app.services.auth_service import ResourceNotFoundError


async def _owned_child(session: AsyncSession, user_id: UUID, child_id: UUID) -> ChildProfile:
    child = await session.scalar(
        select(ChildProfile).where(ChildProfile.id == child_id, ChildProfile.user_id == user_id)
    )
    if child is None:
        raise ResourceNotFoundError("해당 아이 정보를 찾을 수 없습니다.")
    return child


async def create_pronunciation_result(
    session: AsyncSession, user_id: UUID, request: PronunciationResultCreate
) -> PronunciationResult:
    await _owned_child(session, user_id, request.child_profile_id)
    result = PronunciationResult(
        user_id=user_id,
        child_profile_id=request.child_profile_id,
        story_id=request.story_id,
        scene_number=request.scene_number,
        target_word=request.target_word,
        narration=request.narration,
        recorded_at=request.recorded_at,
        no_speech=request.no_speech,
        assessment=request.assessment.model_dump() if request.assessment else None,
    )
    session.add(result)
    await session.commit()
    await session.refresh(result)
    return result


async def list_pronunciation_results(
    session: AsyncSession, user_id: UUID, child_profile_id: UUID | None = None
) -> list[PronunciationResult]:
    if child_profile_id is not None:
        await _owned_child(session, user_id, child_profile_id)
    query = select(PronunciationResult).where(PronunciationResult.user_id == user_id)
    if child_profile_id is not None:
        query = query.where(PronunciationResult.child_profile_id == child_profile_id)
    rows = await session.scalars(
        query.order_by(PronunciationResult.recorded_at.asc(), PronunciationResult.created_at.asc())
    )
    return list(rows.all())
