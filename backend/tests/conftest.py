"""공용 테스트 픽스처 — 설정 환경 백지화 (story 백엔드 conftest 이식·적응).

원본은 `_ENV_PATH` 교체(load_dotenv 방식)였으나, 통합 config는
`dotenv_values` 비변조 방식이라 `config._dotenv`를 빈 dict로 대체한다
(통합 설계 §4.3 — lru_cache 클리어로 단순화).
"""

import os

import pytest

# 로그인 패키지는 앱 조립 시 DB 엔진을 준비한다. 단위 테스트는 실제 DB에
# 연결하지 않지만 설정 검증을 통과할 수 있는 명시적인 테스트 값이 필요하다.
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://test_user:test_password@127.0.0.1:5432/test_db",
)
os.environ.setdefault("JWT_SECRET", "test-only-secret-with-at-least-32-characters")
os.environ.setdefault("LOGIN_DATABASE_INITIALIZE", "false")

# 테스트가 지우는 주변 환경 변수 — 개발자 셸/.env/컨테이너 env_file에 실제
# Azure 값이 있어도 테스트 결과가 달라지면 안 된다 (환경 독립성).
_AMBIENT_ENV_VARS = [
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_STORY_MODEL_NAME",
    "AZURE_STORY_API_KEY",
    "AZURE_IMAGE_ENDPOINT",
    "AZURE_IMAGE_MODEL_NAME",
    "AZURE_IMAGE_API_KEY",
    "AZURE_IMAGE_API_VERSION",
    "AZURE_STORAGE_ACCOUNT_URL",
    "AZURE_STORAGE_CONNECTION_STRING",
    "AZURE_STORAGE_CONTAINER",
    "AZURE_CONTENT_SAFETY_ENDPOINT",
    "AZURE_CONTENT_SAFETY_API_KEY",
    "AZURE_CONTENT_SAFETY_API_VERSION",
    "AZURE_CONTENT_SAFETY_BLOCKLIST",
    "AZURE_EMBEDDING_MODEL_NAME",
    "AZURE_SEARCH_ENDPOINT",
    "AZURE_SEARCH_API_KEY",
    "AZURE_SEARCH_INDEX",
    "AZURE_RAG_ENABLED",
    "AZURE_RAG_TOP_K_PEDAGOGY",
    "AZURE_RAG_TOP_K_SAFETY",
    "AZURE_RAG_MIN_SCORE",
    "CORS_ALLOW_ORIGINS",
    "STORY_API_PUBLIC_BASE",
    "SPEECH_PUBLIC_BASE",
    "PUBLIC_BASE",
]


@pytest.fixture(autouse=True)
def isolated_settings_env(monkeypatch):
    """설정 관련 환경을 테스트마다 백지화한다.

    1) 프로세스 환경 변수 제거 (모듈 임포트를 픽스처 안으로 지연 —
       수집 시점 부작용 방지)
    2) 루트 .env 재로드 차단 (config._dotenv를 빈 dict 공급자로 대체)
    3) lru_cache된 설정/Blob 스토어 캐시 무효화 (테스트 간 누수 방지)
    """
    from app.core import config
    from app.story import router_gen

    for name in _AMBIENT_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(config, "_dotenv", dict)
    router_gen.get_settings.cache_clear()
    router_gen._shared_blob_store.cache_clear()
    yield
    router_gen.get_settings.cache_clear()
    router_gen._shared_blob_store.cache_clear()
