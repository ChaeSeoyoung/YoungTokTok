import re

from app.story.generation.learning_content import level_constraints
from app.story.generation.schemas import LearningLevel, StoryRequest, StoryScene


BLOCKED_PATTERNS = {
    "hate": (r"쪽바리", r"인종차별", r"혐오발언"),
    "violence": (r"죽이(?:기|는|자|다|려)", r"사람을죽(?:여|이다)", r"살인", r"혈흔", r"고문", r"납치"),
    "sexual": (r"성적(?:인|으로)?", r"음란"),
    "risky_behavior": (r"자해", r"자살", r"마약", r"도박"),
}


class UnsafeLearningInput(ValueError):
    pass


class UnsafeGeneratedContent(ValueError):
    pass


def _contains_blocked(text: str) -> bool:
    normalized = re.sub(r"[^0-9a-z가-힣]", "", text.lower())
    return any(
        re.search(pattern, normalized)
        for patterns in BLOCKED_PATTERNS.values()
        for pattern in patterns
    )


def validate_request_safety(request: StoryRequest) -> None:
    for field in ("child_name", "friend_name", "interest", "target_word"):
        if _contains_blocked(getattr(request, field)):
            raise UnsafeLearningInput(f"unsafe_learning_input:{field}")


def validate_scene_safety(scene: StoryScene, level: LearningLevel) -> None:
    expected = scene.expected_utterance or scene.target_word
    combined = " ".join((scene.narration, scene.speak_prompt, expected, scene.image_prompt))
    if _contains_blocked(combined):
        raise UnsafeGeneratedContent("blocked_content")

    constraints = level_constraints(level)
    narration_words = len(scene.narration.split())
    if not constraints.narration_words[0] <= narration_words <= constraints.narration_words[1]:
        raise UnsafeGeneratedContent("narration_length")
    utterance_words = len(expected.split())
    if not constraints.utterance_words[0] <= utterance_words <= constraints.utterance_words[1]:
        raise UnsafeGeneratedContent("utterance_length")
    if scene.target_word not in f"{scene.narration} {expected}":
        raise UnsafeGeneratedContent("missing_target_word")
