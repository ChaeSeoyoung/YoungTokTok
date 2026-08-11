import pytest

from app.core.config import AzureSettings
from app.story.generation.azure_content_safety_client import (
    AzureContentSafetyClient,
    AzureContentSafetyUnavailable,
    AzureContentSafetyViolation,
)


def settings() -> AzureSettings:
    return AzureSettings(
        content_safety_endpoint="https://safety.example.com",
        content_safety_api_key="secret",
        content_safety_blocklist="youngtoktok-child-safety",
    )


@pytest.mark.asyncio
async def test_low_severity_sexual_false_positive_is_allowed():
    async def post(**kwargs):
        return {
            "blocklistsMatch": [],
            "categoriesAnalysis": [{"category": "Sexual", "severity": 2}],
        }

    await AzureContentSafetyClient(settings(), post=post).ensure_safe("애교")


@pytest.mark.asyncio
@pytest.mark.parametrize("category,severity", [("Hate", 2), ("Violence", 2), ("Sexual", 4)])
async def test_unsafe_category_threshold_is_rejected(category, severity):
    async def post(**kwargs):
        return {
            "blocklistsMatch": [],
            "categoriesAnalysis": [{"category": category, "severity": severity}],
        }

    with pytest.raises(AzureContentSafetyViolation):
        await AzureContentSafetyClient(settings(), post=post).ensure_safe("검사 문장")


@pytest.mark.asyncio
async def test_blocklist_match_is_always_rejected():
    async def post(**kwargs):
        return {"blocklistsMatch": [{}], "categoriesAnalysis": []}

    with pytest.raises(AzureContentSafetyViolation):
        await AzureContentSafetyClient(settings(), post=post).ensure_safe("검사 문장")


@pytest.mark.asyncio
async def test_transport_failure_is_reported_as_unavailable():
    async def post(**kwargs):
        raise RuntimeError("offline")

    with pytest.raises(AzureContentSafetyUnavailable):
        await AzureContentSafetyClient(settings(), post=post).ensure_safe("검사 문장")
