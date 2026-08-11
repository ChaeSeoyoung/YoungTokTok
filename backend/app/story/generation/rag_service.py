import asyncio
from typing import Literal

from azure.core.credentials import AzureKeyCredential
from azure.identity import DefaultAzureCredential
from azure.search.documents import SearchClient
from pydantic import BaseModel, Field

from app.core.config import AzureSettings
from app.story.generation.schemas import LearningLevel, StoryRequest


class RagRule(BaseModel):
    rule_id: str
    category: Literal["pedagogy", "safety"]
    title: str
    content: str
    severity: Literal["required", "recommended", "blocked"]
    source_title: str
    source_url: str


class RagContext(BaseModel):
    status: Literal["retrieved", "fallback", "disabled"]
    rules: list[RagRule] = Field(default_factory=list, max_length=5)

    def prompt_text(self, max_chars: int = 3000) -> str:
        text = "\n".join(
            f"- [{rule.rule_id}/{rule.severity}] {rule.content}" for rule in self.rules
        )
        return text[:max_chars]


FALLBACK_RULES = [
    RagRule(
        rule_id="FIXED-PED-01",
        category="pedagogy",
        title="명시적 목표어 학습",
        content="목표 단어를 의미 있는 상황과 연결하고 직접 듣고 말하게 한다.",
        severity="required",
        source_title="영톡톡 고정 교육 규칙",
        source_url="local://fixed/pedagogy",
    ),
    RagRule(
        rule_id="FIXED-SAFE-01",
        category="safety",
        title="아동 안전",
        content="폭력, 혐오, 성적 내용, 자해, 개인정보 추론, 치료 주장을 만들지 않는다.",
        severity="blocked",
        source_title="영톡톡 고정 안전 규칙",
        source_url="local://fixed/safety",
    ),
]


class RagRetriever:
    def __init__(self, settings: AzureSettings, *, search_client=None) -> None:
        self.settings = settings
        self._credential = None
        self.search_client = search_client or (
            self._build_search_client() if settings.rag_enabled else None
        )

    def _build_search_client(self) -> SearchClient:
        if not self.settings.search_endpoint or not self.settings.search_index:
            raise ValueError("Azure AI Search is not configured")
        if self.settings.search_api_key:
            credential = AzureKeyCredential(self.settings.search_api_key)
        else:
            self._credential = DefaultAzureCredential(
                exclude_interactive_browser_credential=True
            )
            credential = self._credential
        return SearchClient(
            endpoint=self.settings.search_endpoint,
            index_name=self.settings.search_index,
            credential=credential,
        )

    async def retrieve(
        self, request: StoryRequest, difficulty: LearningLevel
    ) -> RagContext:
        if self.search_client is None:
            return RagContext(status="disabled")
        try:
            query = (
                f"{request.target_word} {request.interest} {request.theme.value} "
                "한국어 어휘 학습 아동 안전"
            )
            rows = []
            for category, top in (
                ("pedagogy", self.settings.rag_top_k_pedagogy),
                ("safety", self.settings.rag_top_k_safety),
            ):
                filter_text = (
                    f"category eq '{category}' and age_min le {request.child_age} "
                    f"and age_max ge {request.child_age} "
                    f"and levels/any(l: l eq '{difficulty.value}') "
                    f"and themes/any(t: t eq '{request.theme.value}')"
                )
                page_rows = await asyncio.to_thread(
                    lambda category_filter=filter_text, count=top: list(
                        self.search_client.search(
                            search_text=query,
                            search_fields=["content", "title", "source_title"],
                            filter=category_filter,
                            select=[
                                "rule_id",
                                "category",
                                "title",
                                "content",
                                "severity",
                                "source_title",
                                "source_url",
                            ],
                            top=count,
                        )
                    )
                )
                rows.extend(page_rows)

            unique: dict[str, RagRule] = {}
            for row in rows:
                if float(row.get("@search.score", 0.0)) >= self.settings.rag_min_score:
                    unique.setdefault(row["rule_id"], RagRule.model_validate(row))
            rules = list(unique.values())[:5]
            return (
                RagContext(status="retrieved", rules=rules)
                if rules
                else self.fallback()
            )
        except Exception:
            return self.fallback()

    @staticmethod
    def fallback() -> RagContext:
        return RagContext(status="fallback", rules=FALLBACK_RULES)
