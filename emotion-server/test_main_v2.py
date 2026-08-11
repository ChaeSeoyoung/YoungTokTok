from types import SimpleNamespace
from unittest.mock import patch
import sys

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

import main_v2


def test_v2_health_identifies_v2_model():
    response = TestClient(main_v2.app).get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["model_file"] == "GNN_v2.keras"
    assert response.json()["model_version"] == "v2"
    assert main_v2.MODEL_PATH.name == "GNN_v2.keras"
    assert response.json()["model_exists"] == main_v2.MODEL_PATH.is_file()


def test_v2_normalization_scales_each_coordinate_axis_independently():
    points = np.arange(478 * 2, dtype=np.float32).reshape(478, 2)

    normalized = main_v2.normalize_landmarks_for_model(points)

    assert normalized.dtype == np.float32
    np.testing.assert_allclose(normalized.mean(axis=0), [0.0, 0.0], atol=1e-6)
    np.testing.assert_allclose(np.ptp(normalized, axis=0), [1.0, 1.0], atol=1e-6)
    assert np.abs(normalized).max() <= 0.5001


def test_v2_face_mesh_matches_training_static_image_options(monkeypatch):
    options = {}

    def create_face_mesh(**kwargs):
        options.update(kwargs)
        return object()

    fake_mediapipe = SimpleNamespace(
        solutions=SimpleNamespace(face_mesh=SimpleNamespace(FaceMesh=create_face_mesh))
    )
    monkeypatch.setitem(sys.modules, "mediapipe", fake_mediapipe)
    monkeypatch.setattr(main_v2, "_face_mesh", None)

    main_v2.get_face_mesh()

    assert options == {
        "static_image_mode": True,
        "max_num_faces": 1,
        "refine_landmarks": True,
        "min_detection_confidence": 0.5,
    }


def test_v2_model_accepts_normalized_landmarks():
    if not main_v2.MODEL_PATH.is_file():
        pytest.skip("GNN_v2.keras is an external model artifact")
    model = main_v2.get_model()
    probabilities = model.predict(np.zeros((1, 478, 2), dtype=np.float32), verbose=0)
    assert probabilities.shape == (1, 6)
    np.testing.assert_allclose(probabilities.sum(axis=1), 1.0, atol=1e-5)


def test_v2_predict_returns_no_face_fallback_without_camera():
    image = np.zeros((48, 48, 3), dtype=np.uint8)
    encoded_ok, encoded = cv2.imencode(".jpg", image)
    assert encoded_ok
    no_face_mesh = SimpleNamespace(
        process=lambda _image: SimpleNamespace(multi_face_landmarks=[])
    )

    with patch.object(main_v2, "get_face_mesh", return_value=no_face_mesh):
        response = TestClient(main_v2.app).post(
            "/predict",
            files={"file": ("no-face.jpg", encoded.tobytes(), "image/jpeg")},
        )

    assert response.status_code == 200
    assert response.json() == {
        "emotion": "neutral",
        "emotion_label": "neutral",
        "confidence": 0.0,
        "probabilities": {label: 0.0 for label in main_v2.LABELS},
        "fallback": True,
    }


def test_v2_predict_uses_raw_mediapipe_coordinates_for_non_square_image():
    image = np.zeros((20, 80, 3), dtype=np.uint8)
    encoded_ok, encoded = cv2.imencode(".png", image)
    assert encoded_ok
    raw_points = np.column_stack(
        (
            np.linspace(0.1, 0.6, 478, dtype=np.float32),
            np.linspace(0.2, 0.4, 478, dtype=np.float32),
        )
    )
    landmarks = [SimpleNamespace(x=float(x), y=float(y)) for x, y in raw_points]
    face_mesh = SimpleNamespace(
        process=lambda _image: SimpleNamespace(
            multi_face_landmarks=[SimpleNamespace(landmark=landmarks)]
        )
    )

    class CapturingModel:
        def __init__(self):
            self.batch = None

        def predict(self, batch, verbose):
            self.batch = batch.copy()
            return np.array([[0.0, 0.0, 1.0, 0.0, 0.0, 0.0]], dtype=np.float32)

    model = CapturingModel()
    minimum = raw_points.min(axis=0)
    maximum = raw_points.max(axis=0)
    expected = (raw_points - minimum) / (maximum - minimum) - 0.5

    with (
        patch.object(main_v2, "get_face_mesh", return_value=face_mesh),
        patch.object(main_v2, "get_model", return_value=model),
    ):
        response = TestClient(main_v2.app).post(
            "/predict",
            files={"file": ("face.png", encoded.tobytes(), "image/png")},
        )

    assert response.status_code == 200
    assert response.json()["emotion"] == "happy"
    np.testing.assert_allclose(model.batch, expected[np.newaxis, ...], atol=1e-6)


def test_v2_predict_debug_trace_describes_exact_model_input():
    image = np.zeros((20, 80, 3), dtype=np.uint8)
    encoded_ok, encoded = cv2.imencode(".png", image)
    assert encoded_ok
    raw_points = np.column_stack(
        (
            np.linspace(0.1, 0.6, 478, dtype=np.float32),
            np.linspace(0.2, 0.4, 478, dtype=np.float32),
        )
    )
    landmarks = [SimpleNamespace(x=float(x), y=float(y)) for x, y in raw_points]
    face_mesh = SimpleNamespace(
        process=lambda _image: SimpleNamespace(
            multi_face_landmarks=[SimpleNamespace(landmark=landmarks)]
        )
    )

    class FixedModel:
        def predict(self, batch, verbose):
            return np.array([[0.0, 0.0, 1.0, 0.0, 0.0, 0.0]], dtype=np.float32)

    with (
        patch.object(main_v2, "get_face_mesh", return_value=face_mesh),
        patch.object(main_v2, "get_model", return_value=FixedModel()),
    ):
        response = TestClient(main_v2.app).post(
            "/predict",
            data={"debug": "true"},
            files={"file": ("face.png", encoded.tobytes(), "image/png")},
        )

    trace = response.json()["debug"]["local"]
    assert trace["image_bytes"] == len(encoded.tobytes())
    assert trace["image_shape"] == [20, 80, 3]
    assert trace["landmark_count"] == 478
    assert trace["raw_min"] == [0.1, 0.2]
    assert trace["raw_max"] == [0.6, 0.4]
    assert trace["normalized_min"] == [-0.5, -0.5]
    assert trace["normalized_max"] == [0.5, 0.5]
    assert len(trace["image_sha256_16"]) == 16
    assert len(trace["model_input_sha256_16"]) == 16
