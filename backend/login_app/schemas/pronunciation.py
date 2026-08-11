from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AssessmentWord(BaseModel):
    word: str
    accuracy_score: float | None = None
    error_type: str | None = None


class AssessmentDetail(BaseModel):
    recognized_text: str
    pron_score: float
    accuracy: float
    fluency: float
    completeness: float
    words: list[AssessmentWord] = Field(default_factory=list)


class PronunciationResultCreate(BaseModel):
    child_profile_id: UUID
    story_id: str = Field(min_length=1, max_length=150)
    scene_number: int = Field(ge=1, le=100)
    target_word: str = Field(min_length=1, max_length=100)
    narration: str = Field(min_length=1, max_length=500)
    recorded_at: datetime
    no_speech: bool = False
    assessment: AssessmentDetail | None = None


class PronunciationResultResponse(PronunciationResultCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
