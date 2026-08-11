"""Proxy one webcam frame to the local MediaPipe/GNN server."""

import httpx2
from fastapi import APIRouter, File, HTTPException, UploadFile

from app.core.config import (
    get_emotion_server_secret,
    get_emotion_server_timeout,
    get_emotion_server_url,
)
from app.core.http import get_http_client


router = APIRouter(prefix="/api/v1/emotion", tags=["emotion"])
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024


@router.post("/predict")
async def predict(file: UploadFile = File(...)) -> dict:
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail="JPEG, PNG, WEBP 이미지만 분석할 수 있어요.")

    image = await file.read()
    if not image:
        raise HTTPException(status_code=400, detail="이미지 파일이 비어 있어요.")
    if len(image) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="이미지가 너무 커요.")

    secret = get_emotion_server_secret()
    headers = {"X-Emotion-Secret": secret} if secret else None
    try:
        response = await get_http_client().post(
            f"{get_emotion_server_url()}/predict",
            files={
                "file": (
                    file.filename or "webcam.jpg",
                    image,
                    file.content_type,
                )
            },
            headers=headers,
            timeout=get_emotion_server_timeout(),
        )
    except (httpx2.RequestError, httpx2.TimeoutException) as exc:
        raise HTTPException(
            status_code=503,
            detail="로컬 감정 분석 서버에 연결할 수 없어요.",
        ) from exc

    if response.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail="로컬 감정 분석 서버가 요청을 처리하지 못했어요.",
        )

    result = response.json()
    return {
        "emotion": str(result.get("emotion") or result.get("emotion_label") or "neutral"),
        "confidence": float(result.get("confidence") or 0.0),
        "probabilities": result.get("probabilities") or {},
        "face_detected": not bool(result.get("fallback", False)),
    }
