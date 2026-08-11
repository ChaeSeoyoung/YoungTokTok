import base64

import pytest

from app.core.config import AzureSettings
from app.story.generation.azure_client import AzureOpenAIError, AzureStoryClient


class FakePost:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def __call__(self, *, url, headers, json_body, timeout):
        self.calls.append(
            {"url": url, "headers": headers, "json_body": json_body, "timeout": timeout}
        )
        return self.response


FLUX_ENDPOINT = (
    "https://team.services.ai.azure.com/providers/blackforestlabs/v1/flux-2-pro"
)


def settings() -> AzureSettings:
    return AzureSettings(
        image_endpoint=FLUX_ENDPOINT,
        image_api_key="test-key",
        image_model="FLUX.2-pro",
    )


def test_image_configuration_requires_endpoint_and_model():
    assert not AzureSettings().image_enabled
    assert not AzureSettings(image_endpoint="https://example.test").image_enabled
    assert settings().image_enabled


@pytest.mark.asyncio
async def test_generate_image_requests_flux_png_and_decodes_base64():
    expected = b"fake-png-bytes"
    post = FakePost({"data": [{"b64_json": base64.b64encode(expected).decode()}]})
    client = AzureStoryClient(settings(), post=post)

    result = await client.generate_image("safe storybook prompt")

    assert result == expected
    call = post.calls[0]
    # FLUX provider 엔드포인트(전체 URL) + ?api-version=preview
    assert call["url"] == f"{FLUX_ENDPOINT}?api-version=preview"
    assert call["headers"]["api-key"] == "test-key"
    # model은 소문자로 전달 (FLUX.2-pro -> flux.2-pro)
    assert call["json_body"] == {
        "prompt": "safe storybook prompt",
        "n": 1,
        "width": 1024,
        "height": 1024,
        "output_format": "png",
        "model": "flux.2-pro",
    }
    assert call["timeout"] == 120.0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        {"data": []},
        {"data": [{}]},
        {"data": [{"b64_json": "not-base64"}]},
    ],
)
async def test_generate_image_rejects_malformed_response(response):
    client = AzureStoryClient(settings(), post=FakePost(response))

    with pytest.raises(AzureOpenAIError, match="image generation"):
        await client.generate_image("safe storybook prompt")


@pytest.mark.asyncio
async def test_generate_image_retries_429_then_succeeds():
    expected = b"retry-png"

    class Response:
        status_code = 429
        headers = {"retry-after-ms": "0"}

    class RateLimited(Exception):
        response = Response()

    class SequencePost:
        def __init__(self):
            self.calls = 0

        async def __call__(self, **kwargs):
            self.calls += 1
            if self.calls < 3:
                raise RateLimited()
            return {"data": [{"b64_json": base64.b64encode(expected).decode()}]}

    async def no_sleep(_delay):
        return None

    post = SequencePost()
    client = AzureStoryClient(settings(), post=post, sleep=no_sleep)

    assert await client.generate_image("safe prompt") == expected
    assert post.calls == 3
