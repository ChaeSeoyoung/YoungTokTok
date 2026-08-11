"""아동용 리액션(칭찬 스티커) 생성 — 평가 결과 dict → 리액션 dict.

설계: docs/achieve/2026-07-16-child-praise-reaction.md §4
- 순수 함수(Azure 비의존)로 두어 단위 테스트가 쉽다. 표시(카드·보드 렌더링)는
  리액션 JSON을 받는 외부 웹 프론트 담당 (제거 설계 §4.3).
- 문구는 과정 칭찬(노력·행동)으로 작성하고 부정 판정어를 쓰지 않는다 (Dweck 과정 칭찬 연구,
책임 AI 문서: 낮은 점수 원인이 소음·마이크 거리일 수 있음).
- 스티커는 참여만 해도 최소 1개 — 시도 자체를 강화 (토큰 경제).
"""

import random

# 밴드 경계 — 공식 규정이 아닌 프로젝트 초기값 (책임 AI 문서: 임계값은 시나리오별 선정,
# 아동 학습은 성인보다 관대하게). 실측 후 조정한다.
GREAT_THRESHOLD = 80.0
GOOD_THRESHOLD = 60.0

GREAT_MESSAGES = [
    "우와! 또박또박 정말 잘 읽었구나! 최고야!",
    "연습한 게 느껴져! 아주 씩씩하게 잘 읽었어!",
    "발음이 귀에 쏙쏙 들어와! 열심히 읽어줘서 멋져!",
]

GOOD_MESSAGES = [
    "잘 읽었어! 조금만 더 하면 별 세 개야!",
    "열심히 읽은 게 느껴져! 잘하고 있어!",
    "좋아 좋아! 천천히 또박또박, 아주 잘했어!",
]

ENCOURAGE_MESSAGES = [
    "끝까지 읽었네! 도전한 게 제일 멋져!",
    "잘 시도했어! 한 번 더 들어보고 같이 해볼까?",
    "천천히 해도 괜찮아! 다시 한 번 같이 해보자!",
]

NO_SPEECH_MESSAGES = [
    "어라, 소리가 잘 안 들렸어! 마이크에 조금 더 가까이 와서 다시 해볼까?",
    "목소리가 너무 작았나 봐! 씩씩하게 한 번 더 말해볼까?",
]


def _praise_word(words: list[dict]) -> str | None:
    """칭찬에 쓸 단어 — ErrorType == "None"인 단어 중 최고점 (설계 §4.3).

    Omission(발음 안 한 단어)·Insertion(참조 문장에 없는 단어)을 칭찬하면
    잘못된 강화가 되므로 제외. 해당 단어가 없으면 None (문장 칭찬만 사용).
    """
    candidates = [
        w for w in words
        if w.get("error_type") == "None" and w.get("accuracy_score") is not None
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda w: w["accuracy_score"])["word"]


def _focus_word(words: list[dict]) -> str | None:
    """연습 포인트 단어 — 최대 1개 (설계 §4.3 우선순위).

    1) Mispronunciation 중 최저점  2) 없으면 Omission 첫 단어.
    Insertion은 지적하지 않는다 (추임새·반복은 발달상 자연스러움 — 상세 표에는 남음).
    """
    mispronounced = [w for w in words if w.get("error_type") == "Mispronunciation"]
    if mispronounced:
        scored = [w for w in mispronounced if w.get("accuracy_score") is not None]
        pick = min(scored, key=lambda w: w["accuracy_score"]) if scored else mispronounced[0]
        return pick["word"]
    omitted = [w for w in words if w.get("error_type") == "Omission"]
    if omitted:
        return omitted[0]["word"]
    return None


def build_reaction(result: dict) -> dict:
    """assess_wav() 결과 → 리액션 dict.

    반환: {stickers, message, praise_word, focus_word, suggest_retry}
    - 점수는 0-100 float이므로 밴드는 경계값 비교(>= 80 / >= 60)로 판정.
    """
    score = result["pron_score"]
    words = result.get("words", [])

    if score >= GREAT_THRESHOLD:  # 대성공: 지적 생략, 최고점 단어를 칭찬에 사용
        return {
            "stickers": 3,
            "message": random.choice(GREAT_MESSAGES),
            "praise_word": _praise_word(words),
            "focus_word": None,
            "suggest_retry": False,
        }
    if score >= GOOD_THRESHOLD:  # 성공: 칭찬 + 연습 포인트 1개
        return {
            "stickers": 2,
            "message": random.choice(GOOD_MESSAGES),
            "praise_word": _praise_word(words),
            "focus_word": _focus_word(words),
            "suggest_retry": False,
        }
    return {  # 격려: 시도 칭찬 + 듣기 재시도 유도 (책임 AI 문서의 재시도 권장)
        "stickers": 1,
        "message": random.choice(ENCOURAGE_MESSAGES),
        "praise_word": None,
        "focus_word": _focus_word(words),
        "suggest_retry": True,
    }


def build_no_speech_reaction() -> dict:
    """무음·인식 실패용 리액션 — 비난 없는 안내 + 시도 보상 스티커 1개 (설계 §4.2)."""
    return {
        "stickers": 1,
        "message": random.choice(NO_SPEECH_MESSAGES),
        "praise_word": None,
        "focus_word": None,
        "suggest_retry": True,
    }
