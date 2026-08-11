"""speech feature 공용 상수 — assessment·tts·router·audio가 공유.

설계: docs/achieve/2026-07-16-feature-based-backend-structure.md §4.2
"""

# assess_wav()의 기본 참조 문장 (스모크·수동 검증용) — 실서비스 문장 제시는 scene API의
# target_word/speak_prompt가 담당하고, 평가 API는 reference_text를 필수로 받는다
# (docs/achieve/2026-07-18-gradio-dependency-removal.md §4.1).
DEFAULT_REFERENCE_TEXT = "우리팀은 4팀이야"

LOCALE = "ko-KR"

# recognize_once는 침묵 감지 또는 최대 15초에서 발화 종료 판정 (Microsoft Learn)
SINGLE_SHOT_LIMIT_SECONDS = 15

# 학습 문장의 핵심 발화는 원속도보다 조금만 느리게 재생한다.
# -30%는 실제 아동용 화면에서 지나치게 늘어져 -15%로 상향했다.
SLOW_RATE = "-15%"

# TTS API text 상한 — 공개 TTS 프록시 남용(Azure 과금 유출) 방지, 스토리 문장 길이로 충분
# (docs/achieve/2026-07-18-gradio-dependency-removal.md §4.1)
TTS_TEXT_MAX_LENGTH = 200
