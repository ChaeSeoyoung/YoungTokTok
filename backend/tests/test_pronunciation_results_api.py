from datetime import datetime, timezone

from app.main import app
from login_app.models.pronunciation import PronunciationResult
from login_app.schemas.pronunciation import PronunciationResultCreate


def test_integrated_app_exposes_login_and_pronunciation_result_routes() -> None:
    paths = app.openapi()["paths"]
    assert "post" in paths["/api/login/signup"]
    assert "post" in paths["/api/login/login"]
    assert "post" in paths["/api/login/pronunciation-results"]
    assert "get" in paths["/api/login/pronunciation-results"]


def test_pronunciation_result_schema_accepts_nullable_word_scores() -> None:
    payload = PronunciationResultCreate.model_validate(
        {
            "child_profile_id": "79fe204a-6f04-4bce-a04b-5f95fd77f407",
            "story_id": "story-1",
            "scene_number": 1,
            "target_word": "사과",
            "narration": "사과를 찾아요.",
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "no_speech": False,
            "assessment": {
                "recognized_text": "사과를 찾아요.",
                "pron_score": 85,
                "accuracy": 84,
                "fluency": 88,
                "completeness": 100,
                "words": [{"word": "사과", "accuracy_score": None, "error_type": None}],
            },
        }
    )
    assert payload.assessment is not None
    assert payload.assessment.words[0].accuracy_score is None
    assert PronunciationResult.__tablename__ == "login_pronunciation_results"
