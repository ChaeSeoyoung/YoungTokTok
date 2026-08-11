import pytest

from app.core.config import AzureSettings
from app.story.generation.rag_service import RagRetriever
from app.story.generation.schemas import LearningLevel, StoryRequest


class FakeSearch:
    def __init__(self, rows=None, error=None):
        self.rows = rows or []
        self.error = error
        self.calls = []

    def search(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return iter(self.rows)


def request() -> StoryRequest:
    return StoryRequest(
        child_name="민아",
        child_age=7,
        learning_level="auto",
        interest="토끼",
        theme="animal",
        friend_name="영톡이",
        target_word="사과",
        character_gender="girl",
    )


@pytest.mark.asyncio
async def test_search_query_excludes_child_names_and_uses_text_fields():
    search = FakeSearch()
    retriever = RagRetriever(
        AzureSettings(rag_top_k_pedagogy=3, rag_top_k_safety=2),
        search_client=search,
    )

    result = await retriever.retrieve(request(), LearningLevel.LEVEL_2)

    assert "민아" not in search.calls[0]["search_text"]
    assert "영톡이" not in search.calls[0]["search_text"]
    assert "사과" in search.calls[0]["search_text"]
    assert len(search.calls) == 2
    assert all("vector_queries" not in call for call in search.calls)
    assert search.calls[0]["search_fields"] == ["content", "title", "source_title"]
    assert "category eq 'pedagogy'" in search.calls[0]["filter"]
    assert "age_min le 7" in search.calls[0]["filter"]
    assert "levels/any(l: l eq 'level_2')" in search.calls[0]["filter"]
    assert result.status == "fallback"


@pytest.mark.asyncio
async def test_retrieved_rules_are_deduplicated_and_keep_sources():
    row = {
        "rule_id": "PED-01",
        "category": "pedagogy",
        "title": "목표어 학습",
        "content": "목표 단어를 직접 듣고 말하게 한다.",
        "severity": "required",
        "source_title": "Review",
        "source_url": "https://example.test/review",
        "@search.score": 0.8,
    }
    retriever = RagRetriever(
        AzureSettings(rag_min_score=0.1),
        search_client=FakeSearch(rows=[row, row]),
    )

    result = await retriever.retrieve(request(), LearningLevel.LEVEL_2)

    assert result.status == "retrieved"
    assert [rule.rule_id for rule in result.rules] == ["PED-01"]
    assert result.rules[0].source_url == "https://example.test/review"


@pytest.mark.asyncio
async def test_search_failure_returns_local_education_and_safety_rules():
    retriever = RagRetriever(
        AzureSettings(),
        search_client=FakeSearch(error=TimeoutError("search down")),
    )

    result = await retriever.retrieve(request(), LearningLevel.LEVEL_2)

    assert result.status == "fallback"
    assert {rule.category for rule in result.rules} == {"pedagogy", "safety"}
