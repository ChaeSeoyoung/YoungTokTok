from uuid import UUID

from azure.core.exceptions import ResourceNotFoundError
from fastapi.testclient import TestClient

from app.story.router_gen import get_optional_blob_store
from app.main import app


client = TestClient(app)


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


def test_health_endpoint_returns_ok():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_preview_endpoint_returns_template_scene():
    response = client.post("/api/stories/preview", json=valid_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["generation_source"] == "template"
    assert body["difficulty"] == "level_2"
    assert body["scene"]["scene_no"] == 1
    # 커밋 c19b999: 대본 5개 → 1개(다섯 비트를 합친 단일 내레이션)
    assert [scene["scene_no"] for scene in body["scenes"]] == [1, 2, 3, 4, 5]
    assert body["scene"]["target_word"] == "사과"
    assert body["storage_status"] == "not_configured"


def test_preview_endpoint_rejects_invalid_age():
    payload = valid_payload()
    payload["child_age"] = 4

    response = client.post("/api/stories/preview", json=payload)

    assert response.status_code == 422


def test_preview_endpoint_rejects_unsafe_learning_word_with_friendly_message():
    payload = valid_payload()
    payload["target_word"] = "쪽바리"

    response = client.post("/api/stories/preview", json=payload)

    assert response.status_code == 422
    assert response.json()["detail"] == {
        "code": "unsafe_learning_input",
        "message": (
            "이 말로는 안전한 모험을 만들기 어려워요. "
            "다른 단어로 새 모험을 시작해 볼까요?"
        ),
    }


def test_cors_origins_env_var_is_applied_on_app_setup(monkeypatch):
    # 미들웨어는 임포트 시점에 구성된다 — 환경변수(.env 포함)가 반영되어야 한다
    import importlib

    import app.main

    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "https://prod.example.com")
    module = importlib.reload(app.main)
    try:
        response = TestClient(module.app).options(
            "/api/stories/preview",
            headers={
                "Origin": "https://prod.example.com",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert response.status_code == 200
        assert (
            response.headers["access-control-allow-origin"]
            == "https://prod.example.com"
        )
    finally:
        monkeypatch.delenv("CORS_ALLOW_ORIGINS")
        importlib.reload(app.main)


def test_local_vite_origin_is_allowed():
    response = client.options(
        "/api/stories/preview",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


class FakeBlobStore:
    def __init__(self, *, data=b"png-data", error=None):
        self.data = data
        self.error = error
        self.story_ids = []

    async def download_image(self, story_id: UUID, scene_no: int = 1):
        self.story_ids.append((story_id, scene_no))
        if self.error:
            raise self.error
        return self.data


def test_private_image_proxy_returns_png():
    story_id = "12345678-1234-5678-1234-567812345678"
    store = FakeBlobStore()
    app.dependency_overrides[get_optional_blob_store] = lambda: store
    try:
        response = client.get(f"/api/stories/{story_id}/scenes/4/image")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.content == b"png-data"
    assert response.headers["content-type"] == "image/png"
    assert store.story_ids == [(UUID(story_id), 4)]


def test_private_image_proxy_returns_404_for_missing_blob():
    story_id = "12345678-1234-5678-1234-567812345678"
    store = FakeBlobStore(error=ResourceNotFoundError("missing"))
    app.dependency_overrides[get_optional_blob_store] = lambda: store
    try:
        response = client.get(f"/api/stories/{story_id}/scenes/1/image")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404


def test_private_image_proxy_rejects_scene_outside_one_to_five():
    story_id = "12345678-1234-5678-1234-567812345678"
    app.dependency_overrides[get_optional_blob_store] = lambda: FakeBlobStore()
    try:
        response = client.get(f"/api/stories/{story_id}/scenes/6/image")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
