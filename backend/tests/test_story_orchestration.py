from uuid import UUID
import asyncio

import pytest

from app.core.config import AzureSettings
from app.story.generation.schemas import StoryRequest
from app.story.generation.azure_client import (
    AzureOpenAIError,
    GeneratedStoryBundle,
    GeneratedStoryCopy,
    GeneratedStorySceneCopy,
)
from app.story.generation.service import StoryOrchestrator
from app.story.generation.rag_service import RagContext, RagRule

# 커밋 c19b999에서 대본이 5개 → 1개(다섯 비트를 합친 단일 내레이션)로 변경됨.
# 장면 수가 다시 바뀌면 이 상수만 수정한다.
EXPECTED_SCENE_COUNT = 5
EXPECTED_SCENE_NUMBERS = list(range(1, EXPECTED_SCENE_COUNT + 1))


def request_data() -> StoryRequest:
    return StoryRequest(
        child_name="민아",
        child_age=7,
        learning_level="auto",
        interest="토끼",
        theme="princess",
        friend_name="영톡이",
        target_word="사과",
        character_gender="girl",
    )


def enabled_settings() -> AzureSettings:
    return AzureSettings(
        story_endpoint="https://example.openai.azure.com/openai/v1",
        story_model="text-model",
        image_endpoint="https://example.services.ai.azure.com/providers/blackforestlabs/v1/flux-2-pro",
        image_model="image-model",
        storage_account_url="https://storage.blob.core.windows.net",
    )


class FakeAzure:
    def __init__(self, *, text_error=None, failed_image_scene=None, fail_image_once=False):
        self.text_error = text_error
        self.failed_image_scene = failed_image_scene
        self.fail_image_once = fail_image_once
        self.text_scenes = []
        self.image_prompts = []

    def _matches_failed_scene(self, image_prompt) -> bool:
        return f"Scene {self.failed_image_scene} of" in image_prompt

    async def generate_copy(self, request, *, difficulty, scene_no=1):
        self.text_scenes.append(scene_no)
        if self.text_error:
            raise self.text_error
        return GeneratedStoryCopy(
            narration=f"민아와 영톡이의 {scene_no}번째 사과 장면이에요.",
            speak_prompt=f"사과를 {scene_no}번 말해요.",
        )

    async def generate_image(self, image_prompt):
        self.image_prompts.append(image_prompt)
        if self.failed_image_scene and self._matches_failed_scene(image_prompt):
            attempts = sum(
                self._matches_failed_scene(prompt) for prompt in self.image_prompts
            )
            if not self.fail_image_once or attempts == 1:
                raise AzureOpenAIError("image down")
        return f"png-{len(self.image_prompts)}".encode()


class FakeBlob:
    def __init__(self, *, error=None):
        self.error = error
        self.saved = []

    async def save_artifacts(self, story_id, story_data, images):
        if self.error:
            raise self.error
        self.saved.append((story_id, story_data, images))


class FakeRag:
    async def retrieve(self, request, difficulty):
        return RagContext(
            status="retrieved",
            rules=[
                RagRule(
                    rule_id="PED-VOCAB-01",
                    category="pedagogy",
                    title="목표어 연습",
                    content="목표어를 직접 듣고 말한다.",
                    severity="required",
                    source_title="Review",
                    source_url="https://example.test/review",
                )
            ],
        )


@pytest.mark.asyncio
async def test_rag_status_and_sources_are_exposed_in_story_response():
    result = await StoryOrchestrator(
        AzureSettings(),
        rag_retriever=FakeRag(),
    ).create_preview(request_data())

    assert result.rag.status == "retrieved"
    assert result.rag.sources[0].rule_id == "PED-VOCAB-01"


class FakeBundleAzure(FakeAzure):
    def __init__(self):
        super().__init__()
        self.bundle_calls = 0

    async def generate_story(self, request, *, difficulty, rag_context, target_kind):
        self.bundle_calls += 1
        return GeneratedStoryBundle(
            scenes=[
                GeneratedStorySceneCopy(
                    scene_no=number,
                    narration=(
                        f"{request.child_name}는 친구와 즐거운 이야기 속에서 {request.target_word} "
                        f"뜻을 장면 {number}에서 차근차근 천천히 함께 배웠어요."
                    ),
                    speak_prompt=f"{request.target_word} 문장을 말해 볼까요?",
                    expected_utterance=f"{request.target_word} 뜻을 배워요",
                    visual_description=f"safe learning action {number}",
                )
                for number in range(1, 6)
            ]
        )


class FlakyBundleAzure(FakeBundleAzure):
    async def generate_story(self, request, *, difficulty, rag_context, target_kind):
        self.bundle_calls += 1
        if self.bundle_calls == 1:
            raise AzureOpenAIError("first response violated the contract")
        self.bundle_calls -= 1
        return await super().generate_story(
            request,
            difficulty=difficulty,
            rag_context=rag_context,
            target_kind=target_kind,
        )


@pytest.mark.asyncio
async def test_story_text_is_generated_as_one_five_scene_bundle():
    azure = FakeBundleAzure()
    orchestrator = StoryOrchestrator(
        enabled_settings(),
        azure_client=azure,
        blob_store=FakeBlob(),
    )

    result = await orchestrator.create_preview(request_data())

    assert azure.bundle_calls == 1
    assert [scene.scene_no for scene in result.scenes] == [1, 2, 3, 4, 5]
    assert result.generation_source == "azure_openai"


@pytest.mark.asyncio
async def test_invalid_first_story_bundle_is_retried_before_image_generation():
    azure = FlakyBundleAzure()
    orchestrator = StoryOrchestrator(
        enabled_settings(),
        azure_client=azure,
        blob_store=FakeBlob(),
    )

    result = await orchestrator.create_preview(request_data())

    assert azure.bundle_calls == 2
    assert result.generation_source == "azure_openai"


@pytest.mark.asyncio
async def test_all_success_returns_azure_scenes_and_private_proxy_urls():
    azure = FakeAzure()
    blob = FakeBlob()
    orchestrator = StoryOrchestrator(enabled_settings(), azure_client=azure, blob_store=blob)

    result = await orchestrator.create_preview(request_data())

    assert result.generation_source == "azure_openai"
    assert [scene.scene_no for scene in result.scenes] == EXPECTED_SCENE_NUMBERS
    assert azure.text_scenes == EXPECTED_SCENE_NUMBERS
    assert len(azure.image_prompts) == EXPECTED_SCENE_COUNT
    assert result.storage_status == "saved"
    assert [scene.image_url for scene in result.scenes] == [
        f"/api/stories/{result.story_id}/scenes/{number}/image"
        for number in EXPECTED_SCENE_NUMBERS
    ]
    assert result.scene == result.scenes[0]
    assert result.image_url == result.scenes[0].image_url
    saved_id, saved_story, saved_images = blob.saved[0]
    assert isinstance(saved_id, UUID)
    assert saved_story["storage_status"] == "saved"
    assert sorted(saved_images) == EXPECTED_SCENE_NUMBERS


@pytest.mark.asyncio
async def test_text_failure_keeps_template_scenes():
    azure = FakeAzure(text_error=AzureOpenAIError("text down"))
    blob = FakeBlob()
    orchestrator = StoryOrchestrator(enabled_settings(), azure_client=azure, blob_store=blob)

    result = await orchestrator.create_preview(request_data())

    assert result.generation_source == "template"
    assert len(result.scenes) == EXPECTED_SCENE_COUNT
    assert all("민아" in scene.narration for scene in result.scenes)
    assert result.storage_status == "saved"
    assert len(blob.saved[0][2]) == EXPECTED_SCENE_COUNT


@pytest.mark.asyncio
async def test_image_failure_leaves_scene_without_image():
    azure = FakeAzure(failed_image_scene=1)
    blob = FakeBlob()
    orchestrator = StoryOrchestrator(enabled_settings(), azure_client=azure, blob_store=blob)

    result = await orchestrator.create_preview(request_data())

    assert result.storage_status == "saved"
    assert result.scenes[0].image_url is None
    assert sorted(blob.saved[0][2]) == [2, 3, 4, 5]


@pytest.mark.asyncio
async def test_transient_image_failure_is_retried_once():
    azure = FakeAzure(failed_image_scene=1, fail_image_once=True)
    blob = FakeBlob()
    orchestrator = StoryOrchestrator(enabled_settings(), azure_client=azure, blob_store=blob)

    result = await orchestrator.create_preview(request_data())

    assert all(scene.image_url is not None for scene in result.scenes)
    assert sorted(blob.saved[0][2]) == EXPECTED_SCENE_NUMBERS
    assert sum("Scene 1 of" in prompt for prompt in azure.image_prompts) == 2


@pytest.mark.asyncio
async def test_storage_failure_returns_generated_scenes_with_failed_status():
    orchestrator = StoryOrchestrator(
        enabled_settings(),
        azure_client=FakeAzure(),
        blob_store=FakeBlob(error=RuntimeError("storage down")),
    )

    result = await orchestrator.create_preview(request_data())

    assert result.generation_source == "azure_openai"
    assert len(result.scenes) == EXPECTED_SCENE_COUNT
    assert result.storage_status == "failed"
    assert all(scene.image_url is not None for scene in result.scenes)


@pytest.mark.asyncio
async def test_disabled_azure_returns_local_template_scenes():
    result = await StoryOrchestrator(AzureSettings()).create_preview(request_data())

    assert result.generation_source == "template"
    assert result.storage_status == "not_configured"
    assert len(result.scenes) == EXPECTED_SCENE_COUNT


class ConcurrencyAzure(FakeAzure):
    def __init__(self):
        super().__init__()
        self.active = 0
        self.max_active = 0

    async def generate_image(self, image_prompt):
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        await asyncio.sleep(0.01)
        self.active -= 1
        return b"png"


@pytest.mark.asyncio
async def test_image_generation_limits_concurrency_to_two():
    azure = ConcurrencyAzure()
    await StoryOrchestrator(
        enabled_settings(),
        azure_client=azure,
        blob_store=FakeBlob(),
    ).create_preview(request_data())

    assert azure.max_active <= 2
