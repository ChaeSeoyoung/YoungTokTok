"""장면 v1 API 테스트 — 전달 설계 §5.2 계약 + 내부화(통합 설계 §8-3) 반영.

실행: .venv\\Scripts\\python.exe -m pytest tests\\test_story_scenes_v1.py

내부화로 원천 HTTP·MockTransport가 소멸 — 같은 프로세스의 생성 도메인
(preview_store 시딩 + Blob 스토어 대역)으로 같은 계약(경로·필드 5종·캐시 헤더·
404·플레이스홀더)을 검증한다. 502/504는 원천 소멸로 계약에서 제거(계약 개정).
"""

from uuid import UUID, uuid4

import pytest
from azure.core.exceptions import ResourceNotFoundError
from fastapi.testclient import TestClient

from app.main import app
from app.story import router_gen, router_v1
from app.story.generation import preview_store
from app.story.generation.schemas import StoryPreviewResponse, StoryScene

client = TestClient(app)

FIELD_TYPES = {
    "scene_no": int,
    "target_word": str,
    "narration": str,
    "speak_prompt": str,
    "image_url": str,
}


def make_preview(story_id: UUID) -> StoryPreviewResponse:
    scenes = [
        StoryScene(
            scene_no=1,
            target_word="사과",
            narration="영희가 사과나무를 발견했어요.",
            speak_prompt="사과, 하고 말해 볼까요?",
            image_prompt="a watercolor apple tree",
            image_url=f"http://127.0.0.1:8800/api/stories/{story_id}/scenes/1/image",
        ),
        StoryScene(
            scene_no=2,
            target_word="사과",
            narration="파랑이와 함께 사과를 땄어요.",
            speak_prompt="같이 말해 보자!",
            image_prompt="picking apples together",
            image_url=None,  # 이미지 미생성 → 플레이스홀더로 대체돼야 함
        ),
    ]
    return StoryPreviewResponse(
        story_id=story_id,
        difficulty="level_2",
        generation_source="azure_openai",
        storage_status="saved",
        scene=scenes[0],
        scenes=scenes,
    )


class FakeBlobStore:
    """생성 도메인 Blob 스토어 대역 — 호출 횟수로 캐시 동작을 검증한다."""

    def __init__(self, *, data=None, error=None):
        self.data = data
        self.error = error
        self.calls = 0

    async def download_story(self, story_id: UUID):
        self.calls += 1
        if self.error:
            raise self.error
        return self.data


@pytest.fixture(autouse=True)
def _reset_state():
    """캐시·인메모리 스토어 초기화 — 테스트 간 누수 차단."""
    router_v1._scenes_cache.clear()
    router_v1._not_found_cache.clear()
    preview_store._store.clear()
    yield
    router_v1._scenes_cache.clear()
    router_v1._not_found_cache.clear()
    preview_store._store.clear()
    app.dependency_overrides.clear()


def _override_blob(store: FakeBlobStore | None) -> None:
    app.dependency_overrides[router_gen.get_optional_blob_store] = lambda: store


def test_list_scenes_contract_and_placeholder():
    """5필드 계약 + image_url=None → 플레이스홀더 절대 URL (설계 §6 — 내부화 후에도 불변)."""
    story_id = uuid4()
    preview_store.remember(make_preview(story_id))

    res = client.get(f"/api/v1/stories/{story_id}/scenes")

    assert res.status_code == 200, res.text
    scenes = res.json()
    assert [s["scene_no"] for s in scenes] == [1, 2]
    for scene in scenes:
        assert set(scene) == set(FIELD_TYPES)
        for field, typ in FIELD_TYPES.items():
            assert isinstance(scene[field], typ), f"{field}: {type(scene[field])}"
    assert scenes[1]["image_url"] == "http://127.0.0.1:8800/static/scenes/2.png"
    assert res.headers["cache-control"] == "private, max-age=86400, immutable"


def test_blob_fallback_and_cache_hit():
    """preview_store 미스 → Blob 폴백, 두 번째 조회는 캐시 (Blob 호출 1회 유지)."""
    story_id = uuid4()
    store = FakeBlobStore(data=make_preview(story_id).model_dump(mode="json"))
    _override_blob(store)

    first = client.get(f"/api/v1/stories/{story_id}/scenes")
    second = client.get(f"/api/v1/stories/{story_id}/scenes")

    assert first.status_code == 200, first.text
    assert second.status_code == 200
    assert store.calls == 1, f"Blob 호출 {store.calls}회"


def test_single_scene_and_unknown_scene_no():
    story_id = uuid4()
    preview_store.remember(make_preview(story_id))

    res = client.get(f"/api/v1/stories/{story_id}/scenes/1")
    assert res.status_code == 200, res.text
    assert res.json()["scene_no"] == 1
    assert client.get(f"/api/v1/stories/{story_id}/scenes/99").status_code == 404


def test_missing_story_404_with_negative_cache():
    """스토어·Blob 모두 미스 → 404 + 60s negative cache로 반복 조회 방어 (설계 §7.1)."""
    story_id = uuid4()
    store = FakeBlobStore(error=ResourceNotFoundError("missing"))
    _override_blob(store)

    first = client.get(f"/api/v1/stories/{story_id}/scenes")
    second = client.get(f"/api/v1/stories/{story_id}/scenes")

    assert first.status_code == 404 and second.status_code == 404
    assert str(story_id) in first.json()["detail"]
    assert store.calls == 1, f"Blob 호출 {store.calls}회"


def test_missing_story_404_without_storage():
    """storage 미구성 + 스토어 미스 → 404 (dev 환경 계약)."""
    _override_blob(None)
    assert client.get(f"/api/v1/stories/{uuid4()}/scenes").status_code == 404


def test_corrupt_story_json_returns_500():
    """저장된 story.json 계약 위반 → 명시적 500 (구 502 매핑의 계약 개정 — §8-3)."""
    store = FakeBlobStore(data={"broken": True})
    _override_blob(store)
    res = client.get(f"/api/v1/stories/{uuid4()}/scenes")
    assert res.status_code == 500, res.text


def test_invalid_story_id_rejected():
    assert client.get("/api/v1/stories/not-a-uuid/scenes").status_code == 422


def test_cors_preflight_allows_frontend_origin():
    """브라우저 프론트(5173) 교차 출처 GET 허용 (설계 §9)."""
    res = client.options(
        f"/api/v1/stories/{uuid4()}/scenes",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert res.status_code == 200, res.text
    assert res.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_openapi_v1_paths_and_legacy_removed():
    """v1 경로 노출 + 기존 전역 컬렉션(/api/scenes)은 제거됨 (설계 §5.2, 2026-07-22 §8-5 정리).

    deprecated였던 전역 /api/scenes는 프론트 v1 이행 완료 후 삭제됐다 — 이제
    OpenAPI 경로에 존재하지 않아야 한다(회귀 방지).
    """
    spec = client.get("/openapi.json").json()
    assert "/api/v1/stories/{story_id}/scenes" in spec["paths"]
    assert "/api/v1/stories/{story_id}/scenes/{scene_no}" in spec["paths"]
    assert "/api/scenes" not in spec["paths"]
    assert "/api/scenes/{scene_no}" not in spec["paths"]
