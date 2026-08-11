"""FastAPI 통합 백엔드 — 스토리 생성 + 장면 콘텐츠 + 발음 평가·TTS (조립 계층).

설계: branchs/docs/2026-07-21-integrated-backend-design.md §4 (단일 앱 조립)
      docs(공유) 2026-07-17-story-preview-to-speech-scenes-transfer.md (장면 계약)
- 팀 확정: 백엔드는 FastAPI. 감정 인식 등 다른 API도 이 앱에 추가한다.

실행 (포트 8800은 로컬 개발용 — 운영 포트는 변경될 수 있음):
.venv\\Scripts\\uvicorn.exe app.main:app --host 127.0.0.1 --port 8800
또는
.venv\\Scripts\\python.exe app\\main.py

접속:
http://127.0.0.1:8800/health              — 헬스체크
http://127.0.0.1:8800/api/stories/preview — 스토리 생성 (POST)
http://127.0.0.1:8800/api/v1/stories/{id}/scenes — 장면 소비 계약 (프론트용)
http://127.0.0.1:8800/api/v1/speech/assessments — 발음 평가 API (POST, multipart)
http://127.0.0.1:8800/api/v1/speech/tts         — 참조 문장 TTS (GET)
http://127.0.0.1:8800/docs                — OpenAPI 문서 (프론트 팀 계약 확인)
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contextlib import asynccontextmanager  # noqa: E402

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from app.core.config import get_cors_origins  # noqa: E402
from app.core.http import close_http_client  # noqa: E402
from app.emotion.router import router as emotion_router  # noqa: E402
from app.speech.router import router as speech_router  # noqa: E402
from app.story.router_gen import router as stories_gen_router  # noqa: E402
from app.story.router_v1 import router as scenes_v1_router  # noqa: E402
from login_app.api.login import router as login_router  # noqa: E402
from login_app.api.pronunciation import router as pronunciation_router  # noqa: E402
from login_app.db.session import dispose_database, initialize_database  # noqa: E402


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    # FastAPI 0.139에서 on_event API 제거 — 종료 정리는 lifespan으로만 가능
    # 공유 HTTP 클라이언트는 core.http 하나뿐 (내부화 §8-3에서 source_client 소멸)
    if os.getenv("LOGIN_DATABASE_INITIALIZE", "true").lower() not in {"0", "false", "no"}:
        await initialize_database()
    try:
        yield
    finally:
        await close_http_client()
        await dispose_database()


app = FastAPI(title="YoungTokTok Integrated Backend", lifespan=_lifespan)
# 브라우저 프론트(별도 오리진)의 장면 조회 허용 — 오리진 명시, '*' 금지 (전달 설계 §9)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=False,
    # POST: 발음 평가 API. multipart POST는 CORS 단순 요청이지만 커스텀 헤더가 붙는 순간
    # preflight로 전환되므로 명시한다 — 필요 메서드만, '*' 금지 (제거 설계 §2.4-1)
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


app.include_router(scenes_v1_router)
app.include_router(stories_gen_router)
app.include_router(speech_router)
app.include_router(emotion_router)
app.include_router(login_router)
app.include_router(pronunciation_router)
# 장면 이미지 등 정적 파일 — image_url("/static/scenes/1.png")이 가리키는 위치
app.mount("/static", StaticFiles(directory=ROOT / "assets"), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8800)
