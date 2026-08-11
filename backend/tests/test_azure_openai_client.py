import json

import pytest

from app.core.config import AzureSettings
from app.story.generation.schemas import StoryRequest
from app.story.generation.azure_client import AzureOpenAIError, AzureStoryClient


def make_request() -> StoryRequest:
    return StoryRequest(
        child_name="Mina",
        child_age=7,
        learning_level="auto",
        interest="rabbit",
        theme="princess",
        friend_name="Blue",
        target_word="apple",
        character_gender="girl",
    )


def make_settings(**overrides) -> AzureSettings:
    values = {
        "story_endpoint": "https://team.openai.azure.com/openai/v1",
        "story_api_key": "test-key",
        "story_model": "gpt-story",
    }
    values.update(overrides)
    return AzureSettings(**values)


class FakePost:
    def __init__(self, response=None, error=None):
        self.response = response or {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "narration": "Mina found a bright apple with Blue.",
                                "speak_prompt": "Say apple with Mina!",
                            }
                        )
                    }
                }
            ]
        }
        self.error = error
        self.calls = []

    async def __call__(self, *, url, headers, json_body, timeout):
        self.calls.append(
            {"url": url, "headers": headers, "json_body": json_body, "timeout": timeout}
        )
        if self.error:
            raise self.error
        return self.response


def test_text_configuration_requires_endpoint_and_model():
    assert not AzureSettings().text_enabled
    assert not AzureSettings(story_endpoint="https://example.test").text_enabled
    assert make_settings().text_enabled


@pytest.mark.asyncio
async def test_generate_copy_sends_structured_request_with_api_key():
    post = FakePost()
    client = AzureStoryClient(make_settings(), post=post)

    result = await client.generate_copy(make_request(), difficulty="level_2")

    assert result.narration == "Mina found a bright apple with Blue."
    assert result.speak_prompt == "Say apple with Mina!"
    call = post.calls[0]
    # v1 표면: model은 본문에, api-version 없음, deployment는 경로에 없음
    assert call["url"] == "https://team.openai.azure.com/openai/v1/chat/completions"
    assert call["json_body"]["model"] == "gpt-story"
    assert call["headers"]["api-key"] == "test-key"
    assert "Authorization" not in call["headers"]
    assert call["json_body"]["response_format"]["type"] == "json_schema"
    assert call["json_body"]["response_format"]["json_schema"]["strict"] is True
    assert (
        call["json_body"]["response_format"]["json_schema"]["schema"][
            "additionalProperties"
        ]
        is False
    )
    assert "Mina" in call["json_body"]["messages"][1]["content"]
    assert "level_2" in call["json_body"]["messages"][1]["content"]
    assert "exactly as written" in call["json_body"]["messages"][0]["content"]


@pytest.mark.asyncio
async def test_generate_copy_uses_bearer_token_without_api_key():
    post = FakePost()

    async def token_provider():
        return "test-token"

    client = AzureStoryClient(
        make_settings(story_api_key=None),
        post=post,
        token_provider=token_provider,
    )

    await client.generate_copy(make_request(), difficulty="level_2")

    assert post.calls[0]["headers"]["Authorization"] == "Bearer test-token"
    assert "api-key" not in post.calls[0]["headers"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        {"choices": []},
        {"choices": [{"message": {"content": "not-json"}}]},
        {"choices": [{"message": {"content": '{"narration":""}'}}]},
    ],
)
async def test_generate_copy_rejects_malformed_response(response):
    client = AzureStoryClient(make_settings(), post=FakePost(response=response))

    with pytest.raises(AzureOpenAIError):
        await client.generate_copy(make_request(), difficulty="level_2")


@pytest.mark.asyncio
async def test_generate_copy_wraps_transport_error():
    client = AzureStoryClient(
        make_settings(),
        post=FakePost(error=TimeoutError("slow")),
    )

    with pytest.raises(AzureOpenAIError, match="text generation failed"):
        await client.generate_copy(make_request(), difficulty="level_2")


@pytest.mark.asyncio
async def test_generate_story_returns_five_coherent_scenes_in_one_call():
    scenes = [
        {
            "scene_no": number,
            "narration": f"Mina and Blue learn apple in scene {number} together.",
            "speak_prompt": "Say the apple sentence slowly.",
            "expected_utterance": f"apple scene {number}",
            "visual_description": f"learning scene {number}",
        }
        for number in range(1, 6)
    ]
    post = FakePost(
        response={
            "choices": [{"message": {"content": json.dumps({"scenes": scenes})}}]
        }
    )
    client = AzureStoryClient(make_settings(), post=post)

    result = await client.generate_story(
        make_request(),
        difficulty="level_2",
        rag_context="Use explicit vocabulary practice.",
        target_kind="concrete",
    )

    assert [scene.scene_no for scene in result.scenes] == [1, 2, 3, 4, 5]
    assert len(post.calls) == 1
    system_prompt = post.calls[0]["json_body"]["messages"][0]["content"]
    assert "Use explicit vocabulary practice." in system_prompt
    assert "five connected" in system_prompt


@pytest.mark.asyncio
async def test_generate_story_prompt_includes_exact_level_two_length_contract():
    scenes = [
        {
            "scene_no": number,
            "narration": f"Mina and Blue learn apple in scene {number} together.",
            "speak_prompt": "Say the apple sentence slowly.",
            "expected_utterance": f"apple scene {number}",
            "visual_description": f"learning scene {number}",
        }
        for number in range(1, 6)
    ]
    post = FakePost(
        response={
            "choices": [{"message": {"content": json.dumps({"scenes": scenes})}}]
        }
    )
    client = AzureStoryClient(make_settings(), post=post)

    await client.generate_story(
        make_request(),
        difficulty="level_2",
        rag_context="Use explicit vocabulary practice.",
        target_kind="concrete",
    )

    system_prompt = post.calls[0]["json_body"]["messages"][0]["content"]
    assert "12-20 Korean eojeol" in system_prompt
    assert "2-4 Korean eojeol" in system_prompt


@pytest.mark.asyncio
async def test_generate_embedding_uses_configured_embedding_model():
    post = FakePost(response={"data": [{"embedding": [0.1, 0.2, 0.3]}]})
    client = AzureStoryClient(
        make_settings(embedding_model="text-embedding-3-small"),
        post=post,
    )

    result = await client.generate_embedding("사과 어휘 학습")

    assert result == [0.1, 0.2, 0.3]
    assert post.calls[0]["url"].endswith("/embeddings")
    assert post.calls[0]["json_body"]["model"] == "text-embedding-3-small"
