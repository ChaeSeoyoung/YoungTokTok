from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


ShortText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=30),
]
LearningText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
]


class LearningLevel(StrEnum):
    AUTO = "auto"
    LEVEL_1 = "level_1"
    LEVEL_2 = "level_2"
    LEVEL_3 = "level_3"


class StoryTheme(StrEnum):
    DINOSAUR = "dinosaur"
    PRINCESS = "princess"
    ANIMAL = "animal"
    SPACE = "space"
    CAR = "car"
    MAGIC = "magic"


class CharacterGender(StrEnum):
    GIRL = "girl"
    BOY = "boy"


class StoryRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    child_name: ShortText
    child_age: int = Field(ge=5, le=12)
    learning_level: LearningLevel = LearningLevel.AUTO
    interest: ShortText
    theme: StoryTheme
    friend_name: ShortText
    target_word: ShortText
    character_gender: CharacterGender


class StoryScene(BaseModel):
    scene_no: int = Field(ge=1, le=5)
    target_word: ShortText
    # 단일 장면 정책(c19b999)에서 내레이션은 다섯 비트를 합친 문장이라
    # 30자 입력 기준 템플릿 최악 길이(~550자)를 수용해야 한다
    narration: str = Field(min_length=1, max_length=600)
    speak_prompt: str = Field(min_length=1, max_length=100)
    # None keeps previously stored story.json files readable. Public responses
    # always fall back to target_word, so Speech receives a non-empty reference.
    expected_utterance: LearningText | None = None
    image_prompt: str = Field(min_length=1, max_length=1500)
    image_url: str | None = None


class PublicScene(BaseModel):
    """장면 공개 계약 — 스피치 서비스가 pull하는 5필드 (설계 §6).

    image_prompt(LLM 내부)·difficulty 등은 이 모델에 없으므로 응답에서 필터링된다.
    image_url은 절대 URL 또는 None(이미지 미생성) — None의 플레이스홀더 대체는
    소비자(스피치) 쪽 정책이다.
    """

    scene_no: int = Field(ge=1, le=5)
    target_word: ShortText
    narration: str = Field(min_length=1, max_length=600)
    speak_prompt: str = Field(min_length=1, max_length=100)
    expected_utterance: LearningText
    image_url: str | None = None


class RagSource(BaseModel):
    rule_id: str
    category: Literal["pedagogy", "safety"]
    title: str
    source_title: str
    source_url: str


class RagMetadata(BaseModel):
    used: bool = False
    status: Literal["retrieved", "fallback", "disabled"] = "disabled"
    sources: list[RagSource] = Field(default_factory=list, max_length=5)


class StoryPreviewResponse(BaseModel):
    story_id: UUID
    difficulty: LearningLevel
    scene: StoryScene
    scenes: list[StoryScene] = Field(min_length=1, max_length=5)
    generation_source: Literal["template", "azure_openai"]
    storage_status: Literal["not_configured", "saved", "failed"] = "not_configured"
    image_url: str | None = None
    rag: RagMetadata = Field(default_factory=RagMetadata)
