"""Local FastAPI service for MediaPipe landmark extraction and GNN v2 inference.

운영 하드닝(설계: docs/design/2026-07-22-azure-deployment.md):
- 추론(MediaPipe FaceMesh + Keras predict)은 CPU 블로킹이라 **threadpool**으로 오프로드해
  이벤트 루프를 막지 않는다(async 핸들러 안 직접 호출 금지).
- FaceMesh 객체는 thread-safe가 아니므로 추론 구간을 프로세스 전역 Lock으로 직렬화한다.
- 콜드스타트(첫 요청 시 TF import+가중치 로드 수 초~수십 초)를 없애기 위해 lifespan에서 워밍업한다.
- 업로드 크기를 제한해 OOM/DoS를 막는다.
"""

import hashlib
import hmac
import logging
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool


logger = logging.getLogger("emotion.gnn_v2")

LABELS = ("angry", "disgusted", "happy", "neutral", "sad", "surprised")
# 기본값은 레포 레이아웃 기준. 배포 환경에서는 GNN_MODEL_PATH로 오버라이드한다(경로 하드코딩 제거).
_DEFAULT_MODEL_PATH = Path(__file__).parent / "models" / "GNN_v2.keras"
MODEL_PATH = Path(os.getenv("GNN_MODEL_PATH", str(_DEFAULT_MODEL_PATH)))
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
# 웹캠 프레임은 수십~수백 KB 수준. 상한은 넉넉히 두되 대용량 업로드로 인한 OOM/DoS는 차단한다.
MAX_IMAGE_BYTES = int(os.getenv("MAX_IMAGE_BYTES", str(5 * 1024 * 1024)))
# 내부 프록시만 호출하도록 공유 비밀을 검증(설정 시). 미설정이면 검증하지 않는다(로컬 개발).
EMOTION_SERVER_SHARED_SECRET = os.getenv("EMOTION_SERVER_SHARED_SECRET", "")

_model: Any = None
_face_mesh: Any = None
# FaceMesh.process()와 Keras predict()는 thread-safe하지 않다. 추론 구간을 직렬화한다.
_inference_lock = threading.Lock()


def build_graph_features(mesh_points: np.ndarray) -> np.ndarray:
    points = np.asarray(mesh_points, dtype=np.float32)
    if points.shape != (478, 2):
        raise ValueError(f"Expected 478 landmark points, got {points.shape}")
    return points[np.newaxis, ...]


def normalize_landmarks_for_model(mesh_points: np.ndarray) -> np.ndarray:
    """Map each landmark coordinate axis independently to [-0.5, 0.5]."""
    points = np.asarray(mesh_points, dtype=np.float32)
    if points.ndim != 2 or points.shape[1] != 2:
        raise ValueError(f"Expected landmark coordinates shaped (N, 2), got {points.shape}")

    minimum = points.min(axis=0)
    maximum = points.max(axis=0)
    spatial_extent = maximum - minimum
    if np.any(spatial_extent <= 0.0):
        raise ValueError("Landmarks must have positive spatial extent on both axes")

    return ((points - minimum) / spatial_extent - 0.5).astype(np.float32)


def digest16(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()[:16]


def coordinate_pair(values: np.ndarray) -> list[float]:
    return [round(float(value), 6) for value in values]


def get_model():
    global _model
    if _model is None:
        import tensorflow as tf
        from keras import Input, Model
        from keras.layers import (
            BatchNormalization,
            Concatenate,
            Dense,
            Dropout,
            GlobalAveragePooling1D,
            GlobalMaxPooling1D,
        )
        from keras.regularizers import l2
        from mediapipe.python.solutions.face_mesh_connections import (
            FACEMESH_LEFT_IRIS,
            FACEMESH_RIGHT_IRIS,
            FACEMESH_TESSELATION,
        )
        from spektral.layers import GINConv

        if not MODEL_PATH.is_file():
            raise FileNotFoundError(f"Model file not found: {MODEL_PATH}")

        adjacency = np.zeros((478, 478), dtype=np.int8)
        for start, end in FACEMESH_TESSELATION | FACEMESH_LEFT_IRIS | FACEMESH_RIGHT_IRIS:
            adjacency[start, end] = 1
            adjacency[end, start] = 1
        adjacency = tf.sparse.from_dense(tf.convert_to_tensor(adjacency))

        inputs = Input(shape=(478, 2), name="landmarks")
        x = GINConv(32, activation="elu", kernel_regularizer=l2(5e-4), use_bias=True)([inputs, adjacency])
        x = BatchNormalization()(x)
        x = Dropout(0.15)(x)
        x = GINConv(64, activation="elu", kernel_regularizer=l2(5e-4), use_bias=True)([x, adjacency])
        x = BatchNormalization()(x)
        x = Dropout(0.20)(x)
        x = GINConv(64, activation="elu", kernel_regularizer=l2(5e-4), use_bias=True)([x, adjacency])
        x = BatchNormalization()(x)
        x = Dropout(0.25)(x)
        x = Concatenate()([GlobalAveragePooling1D()(x), GlobalMaxPooling1D()(x)])
        x = Dense(128, activation="elu", kernel_regularizer=l2(5e-4))(x)
        x = Dropout(0.35)(x)
        x = Dense(64, activation="elu", kernel_regularizer=l2(5e-4))(x)
        x = Dropout(0.20)(x)
        outputs = Dense(6, activation="softmax", name="emotion")(x)
        _model = Model(inputs=inputs, outputs=outputs)
        _model.load_weights(MODEL_PATH)
    return _model


def get_face_mesh():
    global _face_mesh
    if _face_mesh is None:
        import mediapipe as mp

        _face_mesh = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=True,
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5,
        )
    return _face_mesh


def warmup() -> None:
    """기동 시 모델/FaceMesh를 미리 로드해 첫 요청 콜드스타트를 제거한다.

    모델 파일이 없거나 로드에 실패해도 서비스는 뜨게 둔다(헬스체크가 준비 상태를 보고).
    """
    try:
        with _inference_lock:
            get_face_mesh()
            get_model()
        logger.info("Warmup complete: model and FaceMesh loaded.")
    except Exception:  # noqa: BLE001 - 기동 실패를 막지 않고 로그로 남긴다
        logger.exception("Warmup failed; model will be loaded lazily on first request.")


def infer_emotion(image_bytes: bytes, debug: bool = False) -> dict[str, object]:
    import cv2

    image = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("The uploaded file is not a valid image")
    trace = {
        "image_sha256_16": digest16(image_bytes),
        "image_bytes": len(image_bytes),
        "image_shape": list(image.shape),
    }
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

    # FaceMesh + Keras predict는 thread-safe하지 않으므로 직렬화한다(스레드풀에서 병렬 호출 방지).
    with _inference_lock:
        result = get_face_mesh().process(rgb)
        if not result.multi_face_landmarks:
            response = {
                "emotion": "neutral",
                "emotion_label": "neutral",
                "confidence": 0.0,
                "probabilities": {label: 0.0 for label in LABELS},
                "fallback": True,
            }
            if debug:
                response["debug"] = {"local": {**trace, "landmark_count": 0}}
            return response

        points = np.asarray(
            [[point.x, point.y] for point in result.multi_face_landmarks[0].landmark],
            dtype=np.float32,
        )
        model_points = normalize_landmarks_for_model(points)
        model_input = build_graph_features(model_points)
        probabilities = np.asarray(get_model().predict(model_input, verbose=0))[0]

    best_index = int(np.argmax(probabilities))
    response = {
        "emotion": LABELS[best_index],
        "emotion_label": LABELS[best_index],
        "confidence": float(probabilities[best_index]),
        "probabilities": {label: float(probabilities[index]) for index, label in enumerate(LABELS)},
    }
    if debug:
        response["debug"] = {
            "local": {
                **trace,
                "landmark_count": int(points.shape[0]),
                "raw_min": coordinate_pair(points.min(axis=0)),
                "raw_max": coordinate_pair(points.max(axis=0)),
                "normalized_min": coordinate_pair(model_points.min(axis=0)),
                "normalized_max": coordinate_pair(model_points.max(axis=0)),
                "model_input_sha256_16": digest16(model_input.tobytes()),
            }
        }
    return response


@asynccontextmanager
async def lifespan(_: FastAPI):
    # 서버 프로세스 기동 시 1회 워밍업(콜드스타트 제거). uvicorn/gunicorn 실행 경로에서만 동작.
    await run_in_threadpool(warmup)
    yield


app = FastAPI(title="Local GNN Emotion Server", lifespan=lifespan)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "model_loaded": _model is not None,
        "model_exists": MODEL_PATH.is_file(),
        "model_file": MODEL_PATH.name,
        "model_version": "v2",
    }


@app.post("/predict")
async def predict(
    file: UploadFile = File(...),
    debug: bool = Form(False),
    x_emotion_secret: str | None = Header(default=None),
):
    if EMOTION_SERVER_SHARED_SECRET and not hmac.compare_digest(
        x_emotion_secret or "", EMOTION_SERVER_SHARED_SECRET
    ):
        raise HTTPException(status_code=401, detail="Unauthorized")
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail="JPEG, PNG, WEBP 이미지만 분석할 수 있어요.")
    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="이미지 파일이 비어 있어요.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="이미지가 너무 커요.")
    try:
        # CPU 블로킹 추론은 threadpool에서 실행해 이벤트 루프를 막지 않는다.
        return await run_in_threadpool(infer_emotion, image_bytes, debug)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("Inference failed")
        raise HTTPException(status_code=500, detail=f"모델 추론에 실패했어요: {type(exc).__name__}") from exc
