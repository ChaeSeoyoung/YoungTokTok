"""장면 콘텐츠 v1 REST API — story_id 스코프 (전달 설계 §5.2, 내부화 §8-3).

GET /api/v1/stories/{story_id}/scenes            → 200 list[Scene] | 404
GET /api/v1/stories/{story_id}/scenes/{scene_no} → 200 Scene | 404

- 통합(단일 앱)으로 원천 HTTP 왕복이 소멸 — 같은 프로세스의 생성 도메인
  (preview_store → Blob)을 직접 조회한다 (통합 설계 §8-3).
- 계약 개정: 원천이 사라져 502/504 매핑도 소멸. 경로·필드 5종·캐시 헤더·404는 불변.
- image_url=None(이미지 미생성)은 이 앱의 플레이스홀더 정적 이미지로 대체 —
  v1 계약(required str) 유지 (전달 설계 §6, 구 source_client 정책의 내부화).
"""

from typing import Annotated
from uuid import UUID

from azure.core.exceptions import ResourceNotFoundError
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import ValidationError

from app.core.config import get_public_base
from app.story import router_gen
from app.story.cache import TTLCache
from app.story.generation import preview_store
from app.story.generation.blob_service import BlobArtifactStore
from app.story.generation.schemas import StoryPreviewResponse
from app.story.schemas import Scene

router = APIRouter(prefix="/api/v1/stories", tags=["scenes v1"])

# Blob 폴백 결과만 캐시 — preview_store 적중은 이미 인메모리라 캐시 불필요
# (통합 설계 §4.6 기본안: Blob 왕복 절약 용도로만 유지). TTL은 메모리 관리용.
_scenes_cache = TTLCache(maxsize=1000, ttl_seconds=86400)
# 없는 story_id 반복 조회(오타·만료 링크) 방어 — 짧은 negative cache
_not_found_cache = TTLCache(maxsize=1000, ttl_seconds=60)

_CACHE_CONTROL = "private, max-age=86400, immutable"  # 설계 §3.2
_PLACEHOLDER_IMAGE_COUNT = 3  # assets/scenes/1~3.png


def _not_found(story_id: UUID) -> HTTPException:
    return HTTPException(
        status_code=404, detail=f"스토리 {story_id}을(를) 찾을 수 없습니다"
    )


def _placeholder_image_url(scene_no: int) -> str:
    n = ((scene_no - 1) % _PLACEHOLDER_IMAGE_COUNT) + 1
    return f"{get_public_base()}/static/scenes/{n}.png"


def _to_v1_scenes(preview: StoryPreviewResponse) -> list[Scene]:
    scenes = []
    for public in router_gen._to_public_scenes(preview):
        data = public.model_dump()
        if data["image_url"] is None:
            data["image_url"] = _placeholder_image_url(data["scene_no"])
        scenes.append(Scene.model_validate(data))
    return scenes


async def _load_preview_from_blob(
    story_id: UUID, blob_store: BlobArtifactStore | None
) -> StoryPreviewResponse | None:
    if blob_store is None:
        return None
    try:
        story_data = await blob_store.download_story(story_id)
        return StoryPreviewResponse.model_validate(story_data)
    except ResourceNotFoundError:
        return None
    except (ValueError, ValidationError) as error:
        # 저장된 story.json이 계약과 다르면 조용한 오류 대신 명시적 500
        # (구 프록시의 502 매핑은 원천 소멸로 폐지 — 계약 개정, 통합 설계 §8-3)
        raise HTTPException(
            status_code=500, detail="저장된 스토리 데이터를 읽지 못했습니다"
        ) from error


async def _get_scenes(
    story_id: UUID, blob_store: BlobArtifactStore | None
) -> list[Scene]:
    key = str(story_id)
    if _not_found_cache.get(key):
        raise _not_found(story_id)
    preview = preview_store.recall(story_id)
    if preview is not None:
        return _to_v1_scenes(preview)
    cached = _scenes_cache.get(key)
    if cached is not None:
        return cached
    preview = await _load_preview_from_blob(story_id, blob_store)
    if preview is None:
        _not_found_cache.set(key, True)
        raise _not_found(story_id)
    scenes = _to_v1_scenes(preview)
    _scenes_cache.set(key, scenes)
    return scenes


# 에러 계약을 /docs에 노출 — 내부화로 502/504(원천 오류) 항목 소멸 (계약 개정)
_ERROR_RESPONSES = {
    404: {"description": "존재하지 않는 story_id (negative cache 60s)"},
}

_OptionalBlobStore = Annotated[
    BlobArtifactStore | None, Depends(router_gen.get_optional_blob_store)
]


@router.get("/{story_id}/scenes", responses=_ERROR_RESPONSES)
async def list_story_scenes(
    story_id: UUID, response: Response, blob_store: _OptionalBlobStore
) -> list[Scene]:
    scenes = await _get_scenes(story_id, blob_store)
    response.headers["Cache-Control"] = _CACHE_CONTROL
    return scenes


@router.get(
    "/{story_id}/scenes/{scene_no}",
    responses={
        **_ERROR_RESPONSES,
        404: {"description": "존재하지 않는 story_id 또는 장면 번호"},
    },
)
async def read_story_scene(
    story_id: UUID, scene_no: int, response: Response, blob_store: _OptionalBlobStore
) -> Scene:
    for scene in await _get_scenes(story_id, blob_store):
        if scene.scene_no == scene_no:
            response.headers["Cache-Control"] = _CACHE_CONTROL
            return scene
    raise HTTPException(
        status_code=404, detail=f"장면 {scene_no}을(를) 찾을 수 없습니다"
    )
