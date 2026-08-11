import re
from dataclasses import dataclass
from enum import StrEnum

from app.story.generation.schemas import LearningLevel


class TargetKind(StrEnum):
    CONCRETE = "concrete"
    ACTION = "action"
    STATE_EMOTION = "state_emotion"
    ABSTRACT = "abstract"


@dataclass(frozen=True)
class LevelConstraints:
    narration_words: tuple[int, int]
    utterance_words: tuple[int, int]


_LEVEL_CONSTRAINTS = {
    LearningLevel.LEVEL_1: LevelConstraints((6, 10), (1, 1)),
    LearningLevel.LEVEL_2: LevelConstraints((12, 20), (2, 4)),
    LearningLevel.LEVEL_3: LevelConstraints((20, 32), (5, 8)),
}

_STATE_EMOTION_WORDS = {
    "애교",
    "기쁨",
    "슬픔",
    "화남",
    "두려움",
    "용기",
    "친절",
}
_ABSTRACT_WORDS = {
    "기다림",
    "약속",
    "질서",
    "차례",
    "평화",
    "우정",
    "사랑",
}
_ACTION_WORDS = {"달리기", "걷기", "노래하기", "인사하기", "기다리기"}
_OBJECT_ACTION_PATTERN = re.compile(r"찾(?:았|아|고|는|기)|발견|주웠|꺼냈")


def classify_learning_target(word: str) -> TargetKind:
    normalized = word.strip()
    if normalized in _STATE_EMOTION_WORDS:
        return TargetKind.STATE_EMOTION
    if normalized in _ABSTRACT_WORDS or normalized.endswith(("감", "성", "심")):
        return TargetKind.ABSTRACT
    if normalized in _ACTION_WORDS or normalized.endswith(("하기", "되기")):
        return TargetKind.ACTION
    return TargetKind.CONCRETE


def has_semantic_mismatch(kind: TargetKind, text: str) -> bool:
    if kind not in {TargetKind.ACTION, TargetKind.STATE_EMOTION, TargetKind.ABSTRACT}:
        return False
    return bool(_OBJECT_ACTION_PATTERN.search(text))


def level_constraints(level: LearningLevel) -> LevelConstraints:
    if level is LearningLevel.AUTO:
        raise ValueError("auto level must be resolved before applying constraints")
    return _LEVEL_CONSTRAINTS[level]
