"""환경 설정 로드 — 레포 루트·.env의 단일 진입점.

설계: docs/achieve/2026-07-16-feature-based-backend-structure.md §4.2~4.3
- 시크릿은 루트 .env에만 두고 커밋 금지 (팀 확정).
- 레포 루트(parents[N]) 계산은 이 파일 한 곳에서만 한다 — 모듈 이동 시 인덱스가 어긋나 .env를 조용히 못 찾는 버그 방지.
- feature 패키지는 core만 import할 수 있다 (feature 간 직접 import 금지).
"""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]


class ConfigError(Exception):
    """필수 환경 변수 누락 등 설정 오류 — feature 쪽에서 자기 예외로 변환해 보고."""


@lru_cache(maxsize=1)
def _dotenv() -> dict:
    """루트 .env 1회 로드 — 요청 경로(placeholder URL 절대화 등)에서 호출되므로
    매번 디스크를 읽지 않는다. .env는 프로세스 수명 동안 불변으로 간주."""
    return dict(dotenv_values(ROOT / ".env"))


def get_speech_credentials() -> tuple[str, str]:
    """Azure Speech 자격 증명 — 전용 Speech 리소스를 우선 사용한다.

    컨테이너(ACA)는 시크릿을 환경 변수로 주입하고 .env는 이미지에 넣지 않는다
    (배포 설계 §2.1). 로컬 개발은 기존 .env 흐름 그대로.
    """
    key = (
        os.environ.get("SPEECH_API_KEY")
        or _dotenv().get("SPEECH_API_KEY")
        or os.environ.get("FOUNDRY_KEY")
        or _dotenv().get("FOUNDRY_KEY")
    )
    region = (
        os.environ.get("SPEECH_REGION")
        or _dotenv().get("SPEECH_REGION")
        or os.environ.get("REGION")
        or _dotenv().get("REGION")
    )
    if not key or not region:
        raise ConfigError("환경 변수 또는 .env에서 Speech 키와 지역을 찾지 못했습니다.")
    return key, region


def get_speech_voice_name() -> str:
    """Azure TTS 음성 이름 — 배포 환경 변수 우선, 로컬 .env 폴백."""
    return _env("SPEECH_VOICE_NAME", "ko-KR-SunHiNeural")


def _env(name: str, default: str) -> str:
    """비밀 아닌 배포 설정 — 프로세스 환경 변수 우선, 루트 .env 폴백 (12-factor)."""
    return os.environ.get(name) or _dotenv().get(name) or default


def get_public_base() -> str:
    """이 앱의 공개 오리진 — image_url·플레이스홀더 절대화 기준 (통합 설계 §3.5).

    단일 앱이므로 절대 URL 기준점은 하나다. 프론트는 다른 오리진(3000·5173 등)에서
    <img src>를 해석하므로 상대 경로는 깨진다. 구명 2종(SPEECH_PUBLIC_BASE·
    STORY_API_PUBLIC_BASE)은 이행기 폴백 — 배포 env 이행 완료 후 제거.
    """
    for name in ("PUBLIC_BASE", "SPEECH_PUBLIC_BASE", "STORY_API_PUBLIC_BASE"):
        raw = os.environ.get(name) or _dotenv().get(name)
        if raw:
            return raw.rstrip("/")
    return "http://127.0.0.1:8800"


def get_cors_origins() -> list[str]:
    """브라우저 소비자 오리진 목록 — '*' 금지(팀 원칙), 쉼표 구분 (전달 설계 §9)."""
    raw = _env("CORS_ALLOW_ORIGINS", "http://localhost:5173")
    origins = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    for local_origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
        if local_origin not in origins:
            origins.append(local_origin)
    return origins


def get_emotion_server_url() -> str:
    return _env("EMOTION_SERVER_URL", "http://127.0.0.1:8001").rstrip("/")


def get_emotion_server_secret() -> str | None:
    return _env_opt("EMOTION_SERVER_SHARED_SECRET")


def get_emotion_server_timeout() -> float:
    return float(_env("EMOTION_SERVER_TIMEOUT_SECONDS", "8"))


def _env_opt(name: str) -> str | None:
    """값이 없으면 None — 스토리 생성처럼 '미구성 = 기능 비활성(템플릿 모드)'인 설정용.

    프로세스 환경 변수가 **빈 문자열로 설정된 경우는 명시적 비활성**으로 취급해
    .env로 폴백하지 않는다 — compose가 `AZURE_STORAGE_ACCOUNT_URL: ""`로 로컬
    자격 증명 지연을 차단하는 가드(§7.2)의 의미론과 일치시키기 위함.
    """
    value = os.environ.get(name)
    if value is None:
        value = _dotenv().get(name)
    return value or None


def _env_opt_alias(primary: str, *aliases: str) -> str | None:
    """새 변수명을 우선 사용하고, 팀 공용 .env의 기존 변수명으로 폴백한다."""
    value = _env_opt(primary)
    if value is not None:
        return value
    for alias in aliases:
        value = _env_opt(alias)
        if value is not None:
            return value
    return None


def _normalize_story_endpoint(endpoint: str | None) -> str | None:
    """Foundry 프로젝트 URL을 Azure OpenAI v1 호환 URL로 바꾼다."""
    if not endpoint or ".services.ai.azure.com/api/projects/" not in endpoint:
        return endpoint.rstrip("/") if endpoint else None
    resource = endpoint.split("https://", 1)[-1].split(".services.ai.azure.com", 1)[0]
    return f"https://{resource}.openai.azure.com/openai/v1"


def _default_image_endpoint(foundry_endpoint: str | None) -> str | None:
    if not foundry_endpoint or ".services.ai.azure.com" not in foundry_endpoint:
        return None
    service_base = foundry_endpoint.split("/api/projects/", 1)[0].rstrip("/")
    return f"{service_base}/providers/blackforestlabs/v1/flux-2-pro"


@dataclass(frozen=True, slots=True)
class AzureSettings:
    """스토리 생성 도메인 설정 — 텍스트·이미지가 서로 다른 모델·엔드포인트·키를 쓴다.

    전부 선택값: 미구성이면 텍스트/이미지 생성은 템플릿 폴백, Blob 저장은 스킵.

    env → 설정 매핑 (2026-07-21 팀 .env 실측 반영):
    - 텍스트: story_endpoint=AZURE_OPENAI_ENDPOINT(Azure OpenAI v1 표면, `.../openai/v1`),
      story_model=AZURE_STORY_MODEL_NAME(gpt-5.6-sol), story_api_key=AZURE_STORY_API_KEY.
      코드가 `{endpoint}/chat/completions`(model은 본문, api-version 불필요)로 호출한다.
      주의: `.env`의 AZURE_STORY_ENDPOINT(`.../services.ai.azure.com/api/projects/...`)는
      Foundry Agents용 프로젝트 엔드포인트라 raw chat-completions에 **쓰지 않는다**.
    - 이미지: image_endpoint=AZURE_IMAGE_ENDPOINT(Black Forest Labs FLUX provider 전체 URL),
      image_model=AZURE_IMAGE_MODEL_NAME(FLUX.2-pro), image_api_key=AZURE_IMAGE_API_KEY.
      코드가 `{endpoint}?api-version=preview`로 호출한다(BFL FLUX 계약, 실측 2026-07-21).
    - 인증: 키는 **선택**이다. 키가 있으면 api-key 헤더, 없으면 시스템 MI Bearer로 폴백.
      운영(ACA)은 **키리스 MI**를 쓴다 — 앱 MI에 `Cognitive Services User`(Foundry 추론·
      FLUX provider 필수) + `Cognitive Services OpenAI User`(/openai/v1) 부여. 2026-07-22
      실측: cognitiveservices 스코프 Bearer가 두 엔드포인트 모두 200. 로컬은 MI가 없어
      `.env`의 AZURE_STORY_API_KEY·AZURE_IMAGE_API_KEY(=FOUNDRY_KEY 동일 값) 키 인증을 쓴다.
    """

    story_endpoint: str | None = None
    story_model: str | None = None
    story_api_key: str | None = None
    image_endpoint: str | None = None
    image_model: str | None = None
    image_api_key: str | None = None
    image_api_version: str = "preview"
    storage_account_url: str | None = None
    storage_connection_string: str | None = None
    storage_container: str = "learning-content"
    content_safety_endpoint: str | None = None
    content_safety_api_key: str | None = None
    content_safety_api_version: str = "2024-09-01"
    content_safety_blocklist: str | None = None
    embedding_model: str | None = None
    search_endpoint: str | None = None
    search_api_key: str | None = None
    search_index: str = "youngtoktok-story-rules"
    rag_requested: bool = True
    rag_top_k_pedagogy: int = 3
    rag_top_k_safety: int = 2
    rag_min_score: float = 0.01

    @property
    def text_enabled(self) -> bool:
        # 키는 선택(없으면 MI Bearer 폴백) — 엔드포인트·모델이 있으면 활성
        return bool(self.story_endpoint and self.story_model)

    @property
    def image_enabled(self) -> bool:
        return bool(self.image_endpoint and self.image_model)

    @property
    def storage_enabled(self) -> bool:
        return bool(self.storage_account_url or self.storage_connection_string)

    @property
    def rag_enabled(self) -> bool:
        return bool(
            self.rag_requested
            and self.search_endpoint
            and self.search_index
        )

    @classmethod
    def from_env(cls) -> "AzureSettings":
        foundry_endpoint = _env_opt("FOUNDRY_ENDPOINT")
        return cls(
            story_endpoint=_normalize_story_endpoint(_env_opt("AZURE_OPENAI_ENDPOINT")),
            story_model=_env_opt_alias("AZURE_STORY_MODEL_NAME", "AZURE_OPENAI_MODEL_NAME"),
            story_api_key=_env_opt_alias("AZURE_STORY_API_KEY", "AZURE_OPENAI_API_KEY", "FOUNDRY_KEY"),
            image_endpoint=_env_opt("AZURE_IMAGE_ENDPOINT") or _default_image_endpoint(foundry_endpoint),
            image_model=_env_opt("AZURE_IMAGE_MODEL_NAME") or ("FLUX.2-pro" if foundry_endpoint else None),
            image_api_key=_env_opt_alias("AZURE_IMAGE_API_KEY", "FOUNDRY_KEY"),
            image_api_version=_env("AZURE_IMAGE_API_VERSION", "preview"),
            storage_account_url=_env_opt("AZURE_STORAGE_ACCOUNT_URL"),
            storage_connection_string=_env_opt("AZURE_STORAGE_CONNECTION_STRING"),
            storage_container=_env("AZURE_STORAGE_CONTAINER", "learning-content"),
            content_safety_endpoint=_env_opt("AZURE_CONTENT_SAFETY_ENDPOINT"),
            content_safety_api_key=_env_opt("AZURE_CONTENT_SAFETY_API_KEY"),
            content_safety_api_version=_env(
                "AZURE_CONTENT_SAFETY_API_VERSION", "2024-09-01"
            ),
            content_safety_blocklist=_env_opt("AZURE_CONTENT_SAFETY_BLOCKLIST"),
            embedding_model=_env_opt("AZURE_EMBEDDING_MODEL_NAME"),
            search_endpoint=_env_opt("AZURE_SEARCH_ENDPOINT"),
            search_api_key=_env_opt("AZURE_SEARCH_API_KEY"),
            search_index=_env("AZURE_SEARCH_INDEX", "youngtoktok-story-rules"),
            rag_requested=_env("AZURE_RAG_ENABLED", "true").lower() == "true",
            rag_top_k_pedagogy=int(_env("AZURE_RAG_TOP_K_PEDAGOGY", "3")),
            rag_top_k_safety=int(_env("AZURE_RAG_TOP_K_SAFETY", "2")),
            rag_min_score=float(_env("AZURE_RAG_MIN_SCORE", "0.01")),
        )
