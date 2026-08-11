import json
from pathlib import Path

from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import ResourceNotFoundError
from azure.identity import DefaultAzureCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    SearchableField,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SimpleField,
)

from app.core.config import AzureSettings


KNOWLEDGE = Path(__file__).resolve().parents[1] / "app" / "story" / "knowledge"


def build_search_document(rule: dict) -> dict:
    return dict(rule)


def make_credential(settings: AzureSettings):
    if settings.search_api_key:
        return AzureKeyCredential(settings.search_api_key)
    return DefaultAzureCredential(exclude_interactive_browser_credential=True)


def build_index(name: str) -> SearchIndex:
    collection = "Collection(Edm.String)"
    fields = [
        SimpleField(
            name="id", type=SearchFieldDataType.String, key=True, filterable=True
        ),
        SimpleField(
            name="rule_id", type=SearchFieldDataType.String, filterable=True
        ),
        SimpleField(
            name="category", type=SearchFieldDataType.String, filterable=True
        ),
        SearchableField(name="title", type=SearchFieldDataType.String),
        SearchableField(name="content", type=SearchFieldDataType.String),
        SimpleField(
            name="age_min", type=SearchFieldDataType.Int32, filterable=True
        ),
        SimpleField(
            name="age_max", type=SearchFieldDataType.Int32, filterable=True
        ),
        SearchField(name="levels", type=collection, filterable=True),
        SearchField(name="themes", type=collection, filterable=True),
        SimpleField(
            name="severity", type=SearchFieldDataType.String, filterable=True
        ),
        SearchableField(name="source_title", type=SearchFieldDataType.String),
        SimpleField(name="source_url", type=SearchFieldDataType.String),
    ]
    return SearchIndex(name=name, fields=fields)


def ensure_index(index_client: SearchIndexClient, name: str) -> SearchIndex:
    try:
        return index_client.get_index(name)
    except ResourceNotFoundError:
        return index_client.create_index(build_index(name))


def main() -> None:
    settings = AzureSettings.from_env()
    if not settings.rag_enabled:
        raise RuntimeError("Azure AI Search 환경 변수가 필요합니다.")

    rules = json.loads((KNOWLEDGE / "rag_rules.json").read_text(encoding="utf-8"))
    documents = [build_search_document(rule) for rule in rules]
    credential = make_credential(settings)

    index_client = SearchIndexClient(settings.search_endpoint, credential)
    ensure_index(index_client, settings.search_index)
    results = SearchClient(
        settings.search_endpoint,
        settings.search_index,
        credential,
    ).upload_documents(documents=documents)
    if not all(result.succeeded for result in results):
        raise RuntimeError("일부 RAG 규칙 업로드가 실패했습니다.")
    print(f"indexed={len(documents)}")


if __name__ == "__main__":
    main()
