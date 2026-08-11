"""config 설정 로드 계약 테스트 — env 우선순위·빈 문자열 의미론·공개 오리진 폴백.

실행: .venv\\Scripts\\python.exe -m pytest tests\\test_config_settings.py
- 빈 문자열 env = 명시적 비활성: compose가 `AZURE_STORAGE_ACCOUNT_URL: ""`로
  로컬 DefaultAzureCredential 지연을 차단하는 가드(설계 §7.2)의 전제 —
  .env 폴백으로 새면 가드가 무력화된다.
"""

from app.core import config


def test_empty_env_var_is_explicit_disable_not_fallback(monkeypatch):
    monkeypatch.setenv("AZURE_STORAGE_ACCOUNT_URL", "")
    monkeypatch.setattr(
        config, "_dotenv", lambda: {"AZURE_STORAGE_ACCOUNT_URL": "https://leak.example"}
    )
    settings = config.AzureSettings.from_env()
    assert settings.storage_account_url is None
    assert settings.storage_enabled is False


def test_unset_env_var_falls_back_to_dotenv(monkeypatch):
    monkeypatch.delenv("AZURE_STORAGE_ACCOUNT_URL", raising=False)
    monkeypatch.setattr(
        config,
        "_dotenv",
        lambda: {"AZURE_STORAGE_ACCOUNT_URL": "https://fromfile.example"},
    )
    settings = config.AzureSettings.from_env()
    assert settings.storage_account_url == "https://fromfile.example"
    assert settings.storage_enabled is True


def test_public_base_default_and_trailing_slash():
    assert config.get_public_base() == "http://127.0.0.1:8800"


def test_public_base_fallback_chain(monkeypatch):
    # 구명(이행기 폴백) → 신명 순으로 덮어쓰이는지 (통합 설계 §3.5)
    monkeypatch.setenv("STORY_API_PUBLIC_BASE", "https://story-legacy.example/")
    assert config.get_public_base() == "https://story-legacy.example"
    monkeypatch.setenv("SPEECH_PUBLIC_BASE", "https://speech-legacy.example/")
    assert config.get_public_base() == "https://speech-legacy.example"
    monkeypatch.setenv("PUBLIC_BASE", "https://primary.example/")
    assert config.get_public_base() == "https://primary.example"


def test_team_env_names_are_mapped_to_story_and_image_settings(monkeypatch):
    monkeypatch.setattr(
        config,
        "_dotenv",
        lambda: {
            "AZURE_OPENAI_ENDPOINT": "https://youngtoktok.services.ai.azure.com/api/projects/proj-default",
            "AZURE_OPENAI_MODEL_NAME": "gpt-5.6-sol",
            "AZURE_OPENAI_API_KEY": "story-secret",
            "FOUNDRY_ENDPOINT": "https://youngtoktok.services.ai.azure.com/api/projects/proj-default",
            "FOUNDRY_KEY": "foundry-secret",
        },
    )

    settings = config.AzureSettings.from_env()

    assert settings.story_endpoint == "https://youngtoktok.openai.azure.com/openai/v1"
    assert settings.story_model == "gpt-5.6-sol"
    assert settings.story_api_key == "story-secret"
    assert settings.image_endpoint == "https://youngtoktok.services.ai.azure.com/providers/blackforestlabs/v1/flux-2-pro"
    assert settings.image_model == "FLUX.2-pro"
    assert settings.image_api_key == "foundry-secret"


def test_rag_requires_search_but_not_embedding():
    settings = config.AzureSettings(
        search_endpoint="https://search.example",
        search_index="youngtoktok-story-rules",
        rag_requested=True,
    )

    assert settings.rag_enabled is True
