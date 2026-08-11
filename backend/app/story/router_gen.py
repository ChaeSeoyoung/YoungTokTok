"""스토리 생성 REST API — preview 생성·장면 원천 조회·이미지 프록시 (이식: story 백엔드 api/stories.py).

설계: docs(공유) 2026-07-17-story-preview-to-speech-scenes-transfer.md §5.1·§6
      docs(공유) 2026-07-21-integrated-backend-design.md §8-2 (공존기 이식 — 외부 계약 무변경)

POST /api/stories/preview                      → StoryPreviewResponse
GET  /api/stories/{story_id}/scenes            → 200 list[PublicScene] | 404
GET  /api/stories/{story_id}/scenes/{n}/image  → 200 image/png | 404
"""

from functools import lru_cache
from typing import Annotated
from uuid import UUID

from azure.core.exceptions import ResourceNotFoundError
from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from pydantic import ValidationError

from app.core.config import AzureSettings, get_public_base
from app.story.generation import preview_store
from app.story.generation import image_cache
from app.story.generation.blob_service import BlobArtifactStore
from app.story.generation.schemas import PublicScene, StoryPreviewResponse, StoryRequest
from app.story.generation.service import StoryOrchestrator
from app.story.generation.content_safety import UnsafeLearningInput


router = APIRouter(prefix="/api/stories", tags=["stories"])


@lru_cache
def get_settings() -> AzureSettings:
    # 프로세스당 1회만 .env를 읽는다 (요청마다 디스크 접근 방지)
    return AzureSettings.from_env()


@lru_cache
def _shared_blob_store() -> BlobArtifactStore:
    # BlobServiceClient·자격증명은 스레드 안전 — 프로세스당 1회만 생성해 재사용
    return BlobArtifactStore(get_settings())


def get_story_orchestrator() -> StoryOrchestrator:
    settings = get_settings()
    return StoryOrchestrator(
        settings,
        blob_store=_shared_blob_store() if settings.storage_enabled else None,
    )


def get_blob_store() -> BlobArtifactStore:
    if not get_settings().storage_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return _shared_blob_store()


def get_optional_blob_store() -> BlobArtifactStore | None:
    # 장면 조회는 storage 미구성이어도 인메모리 폴백으로 동작해야 하므로 404 대신 None
    return _shared_blob_store() if get_settings().storage_enabled else None


def _to_public_scenes(preview: StoryPreviewResponse) -> list[PublicScene]:
    base = get_public_base()
    return [
        PublicScene(
            scene_no=scene.scene_no,
            target_word=scene.target_word,
            narration=scene.narration,
            speak_prompt=scene.speak_prompt,
            expected_utterance=scene.expected_utterance or scene.target_word,
            image_url=(
                scene.image_url
                if scene.image_url is None or scene.image_url.startswith("http")
                else f"{base}{scene.image_url}"
            ),
        )
        for scene in preview.scenes
    ]


@router.post("/preview", response_model=StoryPreviewResponse)
async def create_story_preview(
    request: StoryRequest,
    orchestrator: Annotated[StoryOrchestrator, Depends(get_story_orchestrator)],
) -> StoryPreviewResponse:
    try:
        preview = await orchestrator.create_preview(request)
    except UnsafeLearningInput as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "unsafe_learning_input",
                "message": (
                    "이 말로는 안전한 모험을 만들기 어려워요. "
                    "다른 단어로 새 모험을 시작해 볼까요?"
                ),
            },
        ) from error
    preview_store.remember(preview)
    return preview


@router.get("/{story_id}/scenes")
async def get_story_scenes(
    story_id: UUID,
    response: Response,
    blob_store: Annotated[BlobArtifactStore | None, Depends(get_optional_blob_store)],
) -> list[PublicScene]:
    preview = preview_store.recall(story_id)
    if preview is None and blob_store is not None:
        try:
            story_data = await blob_store.download_story(story_id)
            preview = StoryPreviewResponse.model_validate(story_data)
        except ResourceNotFoundError:
            preview = None
        except (ValueError, ValidationError) as error:
            # 저장된 story.json이 계약과 다르면 조용한 오류 대신 명시적 500
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="저장된 스토리 데이터를 읽지 못했습니다",
            ) from error
    if preview is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"스토리 {story_id}을(를) 찾을 수 없습니다",
        )
    # story_id가 버전 키인 불변 데이터 — 재검증 없는 장기 캐시 허용 (설계 §3.2·§5.1)
    response.headers["Cache-Control"] = "private, max-age=86400, immutable"
    return _to_public_scenes(preview)


@router.get("/{story_id}/scenes/{scene_no}/image")
async def get_story_image(
    story_id: UUID,
    scene_no: Annotated[int, Path(ge=1, le=5)],
    blob_store: Annotated[BlobArtifactStore | None, Depends(get_optional_blob_store)],
) -> Response:
    image_bytes = image_cache.recall(story_id, scene_no)
    if image_bytes is not None:
        return Response(
            content=image_bytes,
            media_type="image/png",
            headers={"Cache-Control": "private, max-age=3600"},
        )
    if blob_store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    try:
        image_bytes = await blob_store.download_image(story_id, scene_no)
    except ResourceNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND) from error
    return Response(
        content=image_bytes,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=3600"},
    )
