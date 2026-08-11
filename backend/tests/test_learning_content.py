from app.story.generation.learning_content import (
    TargetKind,
    classify_learning_target,
    has_semantic_mismatch,
    level_constraints,
)
from app.story.generation.schemas import LearningLevel


def test_learning_target_classification_distinguishes_meanings():
    assert classify_learning_target("사과") is TargetKind.CONCRETE
    assert classify_learning_target("달리기") is TargetKind.ACTION
    assert classify_learning_target("애교") is TargetKind.STATE_EMOTION
    assert classify_learning_target("기다림") is TargetKind.ABSTRACT


def test_abstract_and_action_words_cannot_be_found_like_objects():
    assert has_semantic_mismatch(TargetKind.ABSTRACT, "기다림을 발견했어요")
    assert has_semantic_mismatch(TargetKind.ACTION, "달리기를 찾아서 주웠어요")
    assert not has_semantic_mismatch(
        TargetKind.ABSTRACT,
        "민준이는 차례가 올 때까지 기다림의 뜻을 배웠어요",
    )


def test_level_constraints_match_team_learning_ranges():
    level_1 = level_constraints(LearningLevel.LEVEL_1)
    level_2 = level_constraints(LearningLevel.LEVEL_2)
    level_3 = level_constraints(LearningLevel.LEVEL_3)

    assert (level_1.narration_words, level_1.utterance_words) == ((6, 10), (1, 1))
    assert (level_2.narration_words, level_2.utterance_words) == ((12, 20), (2, 4))
    assert (level_3.narration_words, level_3.utterance_words) == ((20, 32), (5, 8))
