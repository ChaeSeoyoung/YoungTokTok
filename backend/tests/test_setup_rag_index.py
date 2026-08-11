import json
from pathlib import Path


KNOWLEDGE = Path(__file__).resolve().parents[1] / "app" / "story" / "knowledge"


def test_rag_rules_have_unique_ids_and_sources():
    rules = json.loads((KNOWLEDGE / "rag_rules.json").read_text(encoding="utf-8"))
    ids = [rule["rule_id"] for rule in rules]

    assert len(rules) == 8
    assert len(ids) == len(set(ids))
    assert {rule["category"] for rule in rules} == {"pedagogy", "safety"}
    assert all(rule["source_url"].startswith("https://") for rule in rules)


def test_search_document_does_not_require_vector_or_mutate_rule():
    from scripts.setup_rag_index import build_search_document

    rule = {"id": "one", "rule_id": "PED-01", "content": "목표 단어 학습"}
    document = build_search_document(rule)

    assert document == rule
    assert document is not rule
    assert "content_vector" not in document


def test_new_search_index_contains_only_text_search_fields():
    from scripts.setup_rag_index import build_index

    index = build_index("youngtoktok-story-rules")

    assert "content" in {field.name for field in index.fields}
    assert "content_vector" not in {field.name for field in index.fields}
    assert index.vector_search is None


def test_existing_search_index_is_preserved():
    from scripts.setup_rag_index import ensure_index

    existing = object()

    class FakeIndexClient:
        def __init__(self):
            self.created = []

        def get_index(self, name):
            assert name == "youngtoktok-story-rules"
            return existing

        def create_index(self, index):
            self.created.append(index)

    client = FakeIndexClient()
    result = ensure_index(client, "youngtoktok-story-rules")

    assert result is existing
    assert client.created == []
