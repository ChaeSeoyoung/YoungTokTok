from fastapi.testclient import TestClient

from app.main import app
from app.emotion import router as emotion_router


class FakeResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        return self._payload


class FakeClient:
    def __init__(self):
        self.request = None

    async def post(self, url, *, files, headers=None, timeout=None):
        self.request = {
            "url": url,
            "files": files,
            "headers": headers,
            "timeout": timeout,
        }
        return FakeResponse(
            200,
            {
                "emotion": "neutral",
                "confidence": 0.8,
                "probabilities": {"neutral": 0.8},
                "fallback": False,
            },
        )


def test_emotion_proxy_forwards_upload_to_local_server(monkeypatch):
    fake_client = FakeClient()
    monkeypatch.setattr(emotion_router, "get_http_client", lambda: fake_client)
    monkeypatch.setattr(
        emotion_router,
        "get_emotion_server_url",
        lambda: "http://127.0.0.1:8001",
    )

    response = TestClient(app).post(
        "/api/v1/emotion/predict",
        files={"file": ("frame.jpg", b"jpeg", "image/jpeg")},
    )

    assert response.status_code == 200
    assert response.json() == {
        "emotion": "neutral",
        "confidence": 0.8,
        "probabilities": {"neutral": 0.8},
        "face_detected": True,
    }
    assert fake_client.request["url"] == "http://127.0.0.1:8001/predict"
    assert fake_client.request["files"]["file"] == (
        "frame.jpg",
        b"jpeg",
        "image/jpeg",
    )


def test_emotion_proxy_maps_no_face_fallback(monkeypatch):
    class NoFaceClient(FakeClient):
        async def post(self, url, *, files, headers=None, timeout=None):
            return FakeResponse(
                200,
                {
                    "emotion": "neutral",
                    "confidence": 0.0,
                    "probabilities": {},
                    "fallback": True,
                },
            )

    monkeypatch.setattr(emotion_router, "get_http_client", NoFaceClient)
    response = TestClient(app).post(
        "/api/v1/emotion/predict",
        files={"file": ("frame.jpg", b"jpeg", "image/jpeg")},
    )

    assert response.status_code == 200
    assert response.json()["face_detected"] is False


def test_emotion_proxy_rejects_non_image_upload():
    response = TestClient(app).post(
        "/api/v1/emotion/predict",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )

    assert response.status_code == 400
