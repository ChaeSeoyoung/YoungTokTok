"""reaction.py 단위 테스트 — 밴드 경계값 + 단어 선정 우선순위 + 불변식 속성 검사.

설계: docs/achieve/2026-07-16-child-praise-reaction.md §5-3
docs/achieve/2026-07-20-pytest-도입-설계.md §3.5.1·§3.5.3 (parametrize·hypothesis)
실행: .venv\\Scripts\\python.exe -m pytest tests\\test_reaction.py
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.speech.reaction import (
    ENCOURAGE_MESSAGES,
    GOOD_MESSAGES,
    GREAT_MESSAGES,
    NO_SPEECH_MESSAGES,
    build_no_speech_reaction,
    build_reaction,
)


def result(pron_score, words=None):
    return {"pron_score": pron_score, "words": words or []}


def word(text, score, error="None"):
    return {"word": text, "accuracy_score": score, "error_type": error}


@pytest.mark.parametrize(
    ("pron_score", "stickers"),
    [(80.0, 3), (79.9, 2), (60.0, 2), (59.9, 1), (100.0, 3), (0.0, 1)],
)
def test_band_boundaries(pron_score, stickers):
    """float 경계 판정: 80/79.9 → 대성공/성공, 60/59.9 → 성공/격려 (설계 §4.2)."""
    assert build_reaction(result(pron_score))["stickers"] == stickers


def test_band_messages_and_retry():
    great = build_reaction(result(95))
    good = build_reaction(result(70))
    enc = build_reaction(result(30))
    assert great["message"] in GREAT_MESSAGES and not great["suggest_retry"]
    assert good["message"] in GOOD_MESSAGES and not good["suggest_retry"]
    assert enc["message"] in ENCOURAGE_MESSAGES and enc["suggest_retry"]


def test_praise_word_excludes_miscues():
    """칭찬 단어는 ErrorType None 중 최고점 — Omission/Insertion 100점도 제외 (설계 §4.3)."""
    words = [
        word("사과", 100, "Insertion"),
        word("바나나", 100, "Omission"),
        word("포도", 85),
        word("수박", 90),
    ]
    assert build_reaction(result(85, words))["praise_word"] == "수박"


def test_praise_word_none_when_no_clean_word():
    words = [word("사과", 50, "Mispronunciation"), word("바나나", 0, "Omission")]
    assert build_reaction(result(65, words))["praise_word"] is None


def test_focus_word_priority():
    """Mispronunciation 최저점 > Omission 첫 단어, Insertion은 지적 안 함 (설계 §4.3)."""
    words = [
        word("어", 10, "Insertion"),
        word("사과", 55, "Mispronunciation"),
        word("바나나", 30, "Mispronunciation"),
        word("포도", 0, "Omission"),
    ]
    assert build_reaction(result(65, words))["focus_word"] == "바나나"

    only_omission = [word("포도", 0, "Omission"), word("수박", 0, "Omission")]
    assert build_reaction(result(65, only_omission))["focus_word"] == "포도"

    only_insertion = [word("어", 10, "Insertion"), word("포도", 90)]
    assert build_reaction(result(65, only_insertion))["focus_word"] is None


def test_great_band_skips_focus():
    """대성공 밴드는 지적 생략, 최고점 단어를 칭찬에 사용 (설계 §4.3-4)."""
    words = [word("사과", 55, "Mispronunciation"), word("포도", 98)]
    r = build_reaction(result(88, words))
    assert r["focus_word"] is None
    assert r["praise_word"] == "포도"


def test_missing_accuracy_score_is_safe():
    """Omission 등에서 accuracy_score가 None이어도 예외 없이 동작."""
    words = [
        {"word": "사과", "accuracy_score": None, "error_type": "Mispronunciation"},
        {"word": "포도", "accuracy_score": None, "error_type": "None"},
    ]
    r = build_reaction(result(65, words))
    assert r["focus_word"] == "사과"
    assert r["praise_word"] is None  # 점수 없는 단어는 칭찬 후보에서 제외


def test_no_speech_reaction():
    """무음·인식 실패도 시도 보상 스티커 1개 + 재시도 유도 (설계 §4.2)."""
    r = build_no_speech_reaction()
    assert r["stickers"] == 1
    assert r["message"] in NO_SPEECH_MESSAGES
    assert r["suggest_retry"] and r["praise_word"] is None and r["focus_word"] is None


# --- 속성 검사 (설계 §3.5.3) — 경계값 표가 "알려진 경계"를, 아래가 "모르는 조합"을 맡는다

_WORD = st.fixed_dictionaries(
    {
        "word": st.text(min_size=1, max_size=8),
        "accuracy_score": st.one_of(st.none(), st.floats(0, 100)),
        "error_type": st.sampled_from(["None", "Mispronunciation", "Omission", "Insertion"]),
    }
)


@given(pron_score=st.floats(0, 100), words=st.lists(_WORD, max_size=8))
def test_reaction_invariants(pron_score, words):
    """임의 점수·단어 목록에서 항상 성립해야 하는 계약 (설계 §4.2·§4.3)."""
    r = build_reaction({"pron_score": pron_score, "words": words})
    assert set(r) == {"stickers", "message", "praise_word", "focus_word", "suggest_retry"}
    assert r["stickers"] in (1, 2, 3)
    assert r["suggest_retry"] is (pron_score < 60.0)
    if pron_score >= 80.0:
        assert r["focus_word"] is None  # 대성공 밴드는 지적 생략
        assert r["message"] in GREAT_MESSAGES
    elif pron_score >= 60.0:
        assert r["message"] in GOOD_MESSAGES
    else:
        assert r["praise_word"] is None
        assert r["message"] in ENCOURAGE_MESSAGES
    if r["praise_word"] is not None:  # 칭찬 단어는 miscue가 될 수 없다
        assert any(
            w["word"] == r["praise_word"] and w["error_type"] == "None" for w in words
        )
