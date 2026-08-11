import pytest

from app.story.generation.content_safety import (
    UnsafeGeneratedContent,
    UnsafeLearningInput,
    validate_request_safety,
    validate_scene_safety,
)
from app.story.generation.schemas import LearningLevel, StoryRequest, StoryScene


def request_with(**changes) -> StoryRequest:
    values = {
        "child_name": "영희",
        "child_age": 7,
        "learning_level": "level_1",
        "interest": "토끼",
        "theme": "animal",
        "friend_name": "영톡이",
        "target_word": "사과",
        "character_gender": "girl",
    }
    values.update(changes)
    return StoryRequest(**values)


@pytest.mark.parametrize("field", ["child_name", "friend_name", "interest", "target_word"])
@pytest.mark.parametrize("value", ["쪽바리", "혈흔", "사 람 을 죽 여"])
def test_unsafe_terms_are_rejected_in_every_input_field(field, value):
    with pytest.raises(UnsafeLearningInput):
        validate_request_safety(request_with(**{field: value}))


def test_harmless_words_are_not_rejected_by_incidental_syllables():
    validate_request_safety(request_with(child_name="해리", target_word="멸치"))


def test_generated_expected_utterance_is_checked_too():
    scene = StoryScene(
        scene_no=1,
        target_word="사과",
        narration="영희는 친구와 빨간 사과를 보며 즐겁게 웃었어요.",
        speak_prompt="천천히 말해 볼까요?",
        expected_utterance="혈흔",
        image_prompt="safe storybook image",
    )

    with pytest.raises(UnsafeGeneratedContent, match="blocked_content"):
        validate_scene_safety(scene, LearningLevel.LEVEL_1)
