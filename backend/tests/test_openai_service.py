from uuid import UUID

import pytest

from app.story.generation.schemas import StoryRequest
from app.story.generation.service import build_template_preview, resolve_difficulty


def make_request(
    *,
    age: int = 7,
    level: str = "auto",
    theme: str = "princess",
    gender: str = "girl",
) -> StoryRequest:
    return StoryRequest(
        child_name="영희",
        child_age=age,
        learning_level=level,
        interest="토끼",
        theme=theme,
        friend_name="파랑이",
        target_word="사과",
        character_gender=gender,
    )


@pytest.mark.parametrize(
    ("age", "expected"),
    [(5, "level_1"), (6, "level_1"), (7, "level_2"), (9, "level_2"), (10, "level_3"), (12, "level_3")],
)
def test_auto_level_uses_age_band(age, expected):
    assert resolve_difficulty(make_request(age=age)).value == expected


def test_explicit_level_overrides_age():
    assert resolve_difficulty(make_request(age=12, level="level_1")).value == "level_1"


@pytest.mark.parametrize(
    ("gender", "appearance"),
    [("girl", "shoulder-length black hair"), ("boy", "short black hair")],
)
def test_image_prompt_uses_gender_appearance(gender, appearance):
    result = build_template_preview(make_request(gender=gender))

    assert appearance in result.scene.image_prompt


@pytest.mark.parametrize(
    ("theme", "gender", "outfit"),
    [
        ("dinosaur", "girl", "explorer outfit"),
        ("princess", "girl", "princess dress"),
        ("princess", "boy", "prince royal outfit"),
        ("animal", "girl", "casual outfit"),
        ("space", "boy", "child-sized spacesuit"),
        ("car", "boy", "casual outfit"),
        ("magic", "girl", "child wizard robe"),
    ],
)
def test_image_prompt_uses_theme_outfit(theme, gender, outfit):
    result = build_template_preview(make_request(theme=theme, gender=gender))

    assert outfit in result.scene.image_prompt


def test_template_preview_personalizes_scene_and_uses_uuid_path_key():
    result = build_template_preview(make_request())

    # 커밋 c19b999: 대본 5개 → 1개(다섯 비트를 합친 단일 내레이션)
    assert len(result.scenes) == 5
    assert [scene.scene_no for scene in result.scenes] == [1, 2, 3, 4, 5]
    assert result.generation_source == "template"
    assert result.difficulty.value == "level_2"
    assert "영희" in result.scene.narration
    assert "파랑이" in result.scene.narration
    assert "사과" in result.scene.narration
    assert result.scene.target_word == "사과"
    assert "사과" in result.scene.speak_prompt
    assert "영희" not in str(result.story_id)
    assert UUID(str(result.story_id)) == result.story_id


def test_template_preview_accepts_max_length_inputs():
    # 각 텍스트 필드는 30자까지 유효하다 — 최악 조합에서도 500이 나면 안 된다
    long_text = "가" * 30
    request = StoryRequest(
        child_name=long_text,
        child_age=7,
        learning_level="auto",
        interest=long_text,
        theme="princess",
        friend_name=long_text,
        target_word=long_text,
        character_gender="girl",
    )

    result = build_template_preview(request)

    assert len(result.scene.narration) <= 600


def test_each_template_scene_keeps_personalization_and_unique_image_prompt():
    request = make_request()
    result = build_template_preview(request)

    assert all(request.child_name in scene.narration for scene in result.scenes)
    assert all(
        request.target_word in (scene.narration + scene.speak_prompt)
        for scene in result.scenes
    )
    assert len({scene.image_prompt for scene in result.scenes}) == len(result.scenes)
