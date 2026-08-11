"""장면 원천 API(GET /api/stories/{story_id}/scenes) 계약 테스트.

설계: docs(공유) 2026-07-17-story-preview-to-speech-scenes-transfer.md §5.1·§6
- 공개 5필드만 노출(image_prompt 등 내부 필드 필터링)
- image_url 절대화(STORY_API_PUBLIC_BASE) · None 통과
- 인메모리 폴백(storage 미구성) · Blob 경로 · 404 · Cache-Control immutable
"""

from uuid import UUID, uuid4

from azure.core.exceptions import ResourceNotFoundError
from fastapi.testclient import TestClient

from app.story.router_gen import get_optional_blob_store
from app.story.generation import image_cache
from app.main import app

client = TestClient(app)

PUBLIC_FIELDS = {
    "scene_no",
    "target_word",
    "narration",
    "speak_prompt",
    "expected_utterance",
    "image_url",
}


def valid_payload() -> dict:
    return {
        "child_name": "영희",
        "child_age": 7,
        "learning_level": "auto",
        "interest": "토끼",
        "theme": "princess",
        "friend_name": "파랑이",
        "target_word": "사과",
        "character_gender": "girl",
    }


def story_json(story_id: str) -> dict:
    return {
        "story_id": story_id,
        "difficulty": "level_2",
        "generation_source": "azure_openai",
        "storage_status": "saved",
        "image_url": f"/api/stories/{story_id}/scenes/1/image",
        "scene": {
            "scene_no": 1,
            "target_word": "사과",
            "narration": "영희가 사과나무를 발견했어요.",
            "speak_prompt": "사과, 하고 말해 볼까요?",
            "image_prompt": "a watercolor apple tree",
            "image_url": f"/api/stories/{story_id}/scenes/1/image",
        },
        "scenes": [
            {
                "scene_no": 1,
                "target_word": "사과",
                "narration": "영희가 사과나무를 발견했어요.",
                "speak_prompt": "사과, 하고 말해 볼까요?",
                "image_prompt": "a watercolor apple tree",
                "image_url": f"/api/stories/{story_id}/scenes/1/image",
            },
            {
                "scene_no": 2,
                "target_word": "사과",
                "narration": "파랑이와 함께 사과를 땄어요.",
                "speak_prompt": "같이 말해 보자!",
                "image_prompt": "picking apples together",
                "image_url": None,
            },
        ],
    }


class FakeStoryBlobStore:
    def __init__(self, *, data=None, error=None):
        self.data = data
        self.error = error

    async def download_story(self, story_id: UUID):
        if self.error:
            raise self.error
        return self.data


def test_scenes_after_preview_uses_memory_fallback():
    # storage 미구성 로컬에서도 preview 직후 조회가 동작해야 한다 (설계 §5.1 dev 폴백)
    preview = client.post("/api/stories/preview", json=valid_payload()).json()

    response = client.get(f"/api/stories/{preview['story_id']}/scenes")

    assert response.status_code == 200
    scenes = response.json()
    assert len(scenes) == len(preview["scenes"])
    assert all(set(scene) == PUBLIC_FIELDS for scene in scenes)
    assert all(scene["expected_utterance"] for scene in scenes)
    assert response.headers["cache-control"] == "private, max-age=86400, immutable"


def test_scenes_from_blob_filters_internal_fields_and_absolutizes_image_url(
    monkeypatch,
):
    monkeypatch.setenv("STORY_API_PUBLIC_BASE", "https://story.example.com")
    story_id = str(uuid4())
    store = FakeStoryBlobStore(data=story_json(story_id))
    app.dependency_overrides[get_optional_blob_store] = lambda: store
    try:
        response = client.get(f"/api/stories/{story_id}/scenes")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    scenes = response.json()
    assert [scene["scene_no"] for scene in scenes] == [1, 2]
    # 내부 필드(image_prompt 등)는 응답 모델이 필터링한다 (설계 §3.5·§6)
    assert all(set(scene) == PUBLIC_FIELDS for scene in scenes)
    assert (
        scenes[0]["image_url"]
        == f"https://story.example.com/api/stories/{story_id}/scenes/1/image"
    )
    # 이미지 미생성(None)은 그대로 — 플레이스홀더는 소비자(스피치) 정책
    assert scenes[1]["image_url"] is None


def test_scenes_returns_404_when_story_missing_everywhere():
    store = FakeStoryBlobStore(error=ResourceNotFoundError("missing"))
    app.dependency_overrides[get_optional_blob_store] = lambda: store
    try:
        response = client.get(f"/api/stories/{uuid4()}/scenes")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404


def test_scenes_returns_404_without_storage_and_memory():
    response = client.get(f"/api/stories/{uuid4()}/scenes")

    assert response.status_code == 404


def test_image_endpoint_serves_generated_image_from_memory_before_blob():
    story_id = uuid4()
    image_cache.remember(story_id, {1: b"generated-png"})

    response = client.get(f"/api/stories/{story_id}/scenes/1/image")

    assert response.status_code == 200
    assert response.content == b"generated-png"
    assert response.headers["content-type"] == "image/png"


def test_scenes_rejects_malformed_story_id():
    assert client.get("/api/stories/not-a-uuid/scenes").status_code == 422


def test_scenes_returns_500_on_corrupt_story_json():
    store = FakeStoryBlobStore(data={"broken": True})
    app.dependency_overrides[get_optional_blob_store] = lambda: store
    try:
        response = client.get(f"/api/stories/{uuid4()}/scenes")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500
