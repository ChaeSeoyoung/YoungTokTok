import pytest
from pydantic import ValidationError

from app.story.generation.schemas import StoryRequest, StoryScene


def valid_request() -> dict:
    return {
        "child_name": "영희",
        "child_age": 7,
        "learning_level": "auto",
        "interest": "토끼",
        "theme": "princess",
        "friend_name": "파랑이",
        "target_word": "사과",
        "character_gender": "girl",
    }


def test_story_request_accepts_approved_input():
    request = StoryRequest(**valid_request())

    assert request.child_name == "영희"
    assert request.child_age == 7
    assert request.theme.value == "princess"


@pytest.mark.parametrize("age", [4, 13])
def test_story_request_rejects_age_outside_five_to_twelve(age):
    data = valid_request()
    data["child_age"] = age

    with pytest.raises(ValidationError):
        StoryRequest(**data)


@pytest.mark.parametrize("field", ["child_name", "friend_name", "target_word"])
def test_story_request_rejects_blank_required_text(field):
    data = valid_request()
    data[field] = "   "

    with pytest.raises(ValidationError):
        StoryRequest(**data)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("learning_level", "level_4"),
        ("theme", "robot"),
        ("character_gender", "unknown"),
    ],
)
def test_story_request_rejects_unknown_enum(field, value):
    data = valid_request()
    data[field] = value

    with pytest.raises(ValidationError):
        StoryRequest(**data)


def test_story_scene_exposes_expected_utterance_for_speech_assessment():
    scene = StoryScene(
        scene_no=1,
        target_word="사과",
        narration="영희는 빨간 사과를 보았어요.",
        speak_prompt="'사과'라고 말해 볼까요?",
        expected_utterance="사과",
        image_prompt="a red apple",
    )

    assert scene.expected_utterance == "사과"
