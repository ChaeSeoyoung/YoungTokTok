"""Scene 응답 모델 — 프론트와의 JSON 계약 (필드 5종).

설계: docs/achieve/2026-07-17-scene-content-api.md §4.2
- image_url은 str — Pydantic v2 HttpUrl은 절대 URL만 허용해
  상대 경로("/static/scenes/1.png") 서빙과 충돌한다 (설계 §2.2).
"""

from pydantic import BaseModel, Field


class Scene(BaseModel):
    scene_no: int = Field(ge=1)  # 장면 번호는 1부터
    target_word: str = Field(min_length=1)  # 빈 참조 텍스트가 발음 평가로 흘러가는 것 차단
    narration: str
    speak_prompt: str
    image_url: str  # 상대/절대 URL 모두 수용
