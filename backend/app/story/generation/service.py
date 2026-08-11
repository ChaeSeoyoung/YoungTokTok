import asyncio
from uuid import uuid4

from app.core.config import AzureSettings
from app.story.generation.schemas import (
    CharacterGender,
    LearningLevel,
    StoryPreviewResponse,
    RagMetadata,
    RagSource,
    StoryRequest,
    StoryScene,
    StoryTheme,
)
from app.story.generation import image_cache
from app.story.generation.azure_client import AzureOpenAIError, AzureStoryClient
from app.story.generation.blob_service import BlobArtifactStore
from app.story.generation.korean_language import with_josa
from app.story.generation.korean_language import normalize_known_josa
from app.story.generation.learning_content import (
    classify_learning_target,
    has_semantic_mismatch,
)
from app.story.generation.content_safety import (
    UnsafeGeneratedContent,
    UnsafeLearningInput,
    validate_request_safety,
    validate_scene_safety,
)
from app.story.generation.azure_content_safety_client import (
    AzureContentSafetyClient,
    AzureContentSafetyUnavailable,
    AzureContentSafetyViolation,
)
from app.story.generation.rag_service import RagRetriever


THEME_LABELS = {
    StoryTheme.DINOSAUR: "공룡",
    StoryTheme.PRINCESS: "왕국",
    StoryTheme.ANIMAL: "동물",
    StoryTheme.SPACE: "우주",
    StoryTheme.CAR: "자동차",
    StoryTheme.MAGIC: "마법",
}

THEME_OUTFITS = {
    StoryTheme.DINOSAUR: "child-friendly explorer outfit",
    StoryTheme.ANIMAL: "bright casual outfit",
    StoryTheme.SPACE: "child-sized spacesuit",
    StoryTheme.CAR: "bright casual outfit",
    StoryTheme.MAGIC: "child wizard robe",
}

CHARACTER_APPEARANCE = {
    CharacterGender.GIRL: "a Korean girl with shoulder-length black hair",
    CharacterGender.BOY: "a Korean boy with short black hair",
}


def resolve_difficulty(request: StoryRequest) -> LearningLevel:
    if request.learning_level is not LearningLevel.AUTO:
        return request.learning_level
    if request.child_age <= 6:
        return LearningLevel.LEVEL_1
    if request.child_age <= 9:
        return LearningLevel.LEVEL_2
    return LearningLevel.LEVEL_3


def _outfit_for(request: StoryRequest) -> str:
    if request.theme is StoryTheme.PRINCESS:
        return (
            "princess dress"
            if request.character_gender is CharacterGender.GIRL
            else "prince royal outfit"
        )
    return THEME_OUTFITS[request.theme]


def _legacy_build_template_preview(request: StoryRequest) -> StoryPreviewResponse:
    level = resolve_difficulty(request)
    appearance = CHARACTER_APPEARANCE[request.character_gender]
    outfit = _outfit_for(request)
    base_image_prompt = (
        "Simple warm pastel children's storybook illustration. "
        f"Main character: {appearance}, wearing a {outfit}. "
        f"Companion: a friendly {request.interest} named {request.friend_name}. "
        f"Show exactly one prominent {request.target_word}. "
        "At most two characters, plain uncluttered background, consistent character design, "
        "safe educational mood, no text, no letters, no logo, no copyrighted character, "
        "no violence, no fear."
    )

    narrations = [
        f"{request.child_name}와 {request.friend_name}가 {THEME_LABELS[request.theme]} 모험을 시작했어요. 오늘의 말은 {request.target_word}예요.  \n {request.child_name}는 {request.interest} 친구와 길을 걸으며 {request.target_word}라는 말을 떠올렸어요. \n {request.child_name}가 발견한 것은 바로 {request.target_word}! {request.friend_name}도 반갑게 웃었어요. \n {request.child_name}와 {request.friend_name}가 함께 말했어요. {request.target_word}! \n {request.child_name}는 {request.target_word} 말을 또박또박 연습하고 모험을 멋지게 마쳤어요.",
    ]
    story_beats = [
        "the two friends begin their adventure",
        "the friends follow a simple path and look around",
        "the child discovers the target object",
        "the child and companion practice saying the target word",
        "the friends celebrate completing the learning adventure",
    ]
    total_scenes = len(narrations)
    scenes = [
        StoryScene(
            scene_no=index,
            target_word=request.target_word,
            narration=narration,
            speak_prompt=f"{request.target_word}를 같이 말해 볼까요?",
            expected_utterance=request.target_word,
            image_prompt=(
                f"Scene {index} of {total_scenes}, {story_beats[index - 1]}. "
                f"{base_image_prompt}"
            ),
        )
        for index, narration in enumerate(narrations, start=1)
    ]

    return StoryPreviewResponse(
        story_id=uuid4(),
        difficulty=level,
        generation_source="template",
        scene=scenes[0],
        scenes=scenes,
    )


def _practice_prompt(request: StoryRequest, level: LearningLevel) -> str:
    target_label = with_josa(request.target_word, "이라는/라는")
    if level is LearningLevel.LEVEL_1:
        return f"{with_josa(request.child_name, '아/야')}, {target_label} 말을 해 볼까요?"
    return (
        f"{with_josa(request.child_name, '아/야')}, {target_label} 말이 들어간 "
        "아래 문장을 천천히 말해 볼까요?"
    )


def _expected_utterance(request: StoryRequest, level: LearningLevel, scene_no: int) -> str:
    if level is LearningLevel.LEVEL_1:
        return request.target_word
    if level is LearningLevel.LEVEL_2:
        endings = ("뜻을 배워요", "함께 생각해요", "쉽게 이해해요", "넣어 말해요", "기억해요")
        return f"{request.target_word} {endings[scene_no - 1]}"
    endings = (
        "뜻을 친구와 천천히 함께 배워요",
        "쓰이는 상황을 친구와 함께 생각해요",
        "의미를 쉬운 예시로 함께 이해해요",
        "들어간 문장을 천천히 또박또박 말해요",
        "뜻과 쓰임을 친구와 함께 기억해요",
    )
    return f"{request.target_word} {endings[scene_no - 1]}"


def _five_scene_narrations(request: StoryRequest, level: LearningLevel) -> list[str]:
    name_topic = with_josa(request.child_name, "은/는")
    friend_with = with_josa(request.friend_name, "과/와")
    target_topic = with_josa(request.target_word, "은/는")
    target_object = with_josa(request.target_word, "을/를")
    if level is LearningLevel.LEVEL_1:
        return [
            f"{name_topic} {friend_with} 오늘 {request.target_word} 말을 함께 배워요.",
            f"{name_topic} {friend_with} {request.target_word} 뜻을 천천히 생각해요.",
            f"{name_topic} {target_topic} 쓰이는 상황을 함께 살펴봐요.",
            f"{name_topic} {target_object} 함께 넣어 또박또박 말해요.",
            f"{name_topic} 오늘 배운 {target_object} 즐겁게 기억해요.",
        ]
    if level is LearningLevel.LEVEL_2:
        return [
            f"{name_topic} {friend_with} 신나는 학습 모험을 즐겁게 시작했어요. 오늘은 {request.target_word} 뜻을 천천히 생각했어요.",
            f"{name_topic} 주변의 여러 상황을 차분히 살펴보았어요. {target_topic} 언제 쓰이는 말인지 서로 이야기했어요.",
            f"{name_topic} 친구의 설명을 귀 기울여 들었어요. {request.target_word} 의미를 쉬운 생활 장면과 연결했어요.",
            f"{name_topic} {target_object} 넣은 짧은 문장을 만들었어요. 둘은 자연스러운 목소리로 천천히 따라 말했어요.",
            f"{name_topic} 오늘 배운 {target_object} 함께 또박또박 말했어요. 친구는 노력한 모습을 따뜻하게 칭찬했어요.",
        ]
    return [
        f"{name_topic} {friend_with} 새로운 학습 모험을 시작했어요. 두 친구는 서로 이야기하며 차근차근 오늘 배울 {request.target_word} 뜻을 생활 속 경험과 연결해 생각했어요.",
        f"{name_topic} 주변에서 일어나는 여러 상황을 자세히 살펴보았어요. 두 친구는 쉬운 예시를 떠올리며 {target_topic} 어떤 때 쓰이는 말인지 서로 차분하게 이야기했어요.",
        f"{name_topic} 친구의 설명을 끝까지 귀 기울여 들었어요. 그리고 서로 생각을 자세히 나누면서 {request.target_word} 의미를 알맞은 행동과 표정에 연결하며 천천히 이해했어요.",
        f"{name_topic} {target_object} 자연스럽게 넣은 문장을 직접 만들었어요. 두 친구는 여러 번 함께 연습하면서 뜻을 생각하고 정확하고 또박또박 문장을 따라 말했어요.",
        f"{name_topic} 오늘 배운 {target_object} 다시 말하며 뜻과 쓰임을 정리했어요. 두 친구는 배운 내용을 서로 설명하면서 끝까지 노력한 모습을 칭찬하고 함께 기뻐했어요.",
    ]


def _build_five_scene_template(request: StoryRequest) -> StoryPreviewResponse:
    level = resolve_difficulty(request)
    appearance = CHARACTER_APPEARANCE[request.character_gender]
    outfit = _outfit_for(request)
    style_lock = (
        "Warm pastel Korean children's storybook illustration, consistent character sheet. "
        f"Main character: {appearance}, wearing a {outfit}. "
        f"Same friendly companion named {request.friend_name} in every scene. "
        "Keep identical face, hair, body proportions, clothing, line work, palette, and lighting. "
        "At most two characters, uncluttered background, no text, no logo, no violence, no fear."
    )
    beats = (
        "begin a friendly learning adventure",
        "observe an everyday situation",
        "understand the target meaning through visible actions",
        "practice a natural sentence together",
        "celebrate learning success",
    )
    narrations = _five_scene_narrations(request, level)
    scenes = [
        StoryScene(
            scene_no=index,
            target_word=request.target_word,
            narration=narration,
            speak_prompt=_practice_prompt(request, level),
            expected_utterance=_expected_utterance(request, level, index),
            image_prompt=(
                f"Scene {index} of 5: {beats[index - 1]}. {style_lock} "
                f"Represent the meaning of {request.target_word} through a concrete child-friendly situation."
            ),
        )
        for index, narration in enumerate(narrations, start=1)
    ]
    return StoryPreviewResponse(
        story_id=uuid4(),
        difficulty=level,
        generation_source="template",
        scene=scenes[0],
        scenes=scenes,
    )


# Keep the public function name while replacing the legacy one-scene template.
build_template_preview = _build_five_scene_template


class StoryOrchestrator:
    def __init__(
        self,
        settings: AzureSettings,
        *,
        azure_client=None,
        blob_store=None,
        rag_retriever=None,
        content_safety_client=None,
    ) -> None:
        self.settings = settings
        self._azure_client = azure_client
        self._blob_store = blob_store
        self._rag_retriever = rag_retriever
        self._content_safety_client = content_safety_client

    async def create_preview(self, request: StoryRequest) -> StoryPreviewResponse:
        validate_request_safety(request)
        safety_client = self._content_safety_client
        if safety_client is None and (
            self.settings.content_safety_endpoint and self.settings.content_safety_api_key
        ):
            safety_client = AzureContentSafetyClient(self.settings)
        if safety_client is not None:
            try:
                await safety_client.ensure_safe(
                    " ".join(
                        (
                            request.child_name,
                            request.friend_name,
                            request.interest,
                            request.target_word,
                        )
                    )
                )
            except AzureContentSafetyViolation as error:
                raise UnsafeLearningInput("unsafe_learning_input:azure") from error
            except AzureContentSafetyUnavailable:
                pass

        preview = build_template_preview(request)
        azure_client = self._azure_client
        if azure_client is None and (self.settings.text_enabled or self.settings.image_enabled):
            azure_client = AzureStoryClient(self.settings)

        rag_retriever = self._rag_retriever or RagRetriever(self.settings)
        rag_context = await rag_retriever.retrieve(request, preview.difficulty)
        preview = preview.model_copy(
            update={
                "rag": RagMetadata(
                    used=bool(rag_context.rules),
                    status=rag_context.status,
                    sources=[
                        RagSource(
                            rule_id=rule.rule_id,
                            category=rule.category,
                            title=rule.title,
                            source_title=rule.source_title,
                            source_url=rule.source_url,
                        )
                        for rule in rag_context.rules
                    ],
                )
            }
        )
        async def generate_validated_scenes():
            target_kind = classify_learning_target(request.target_word)
            bundle = await azure_client.generate_story(
                request,
                difficulty=preview.difficulty.value,
                rag_context=rag_context.prompt_text(),
                target_kind=target_kind.value,
            )
            known_words = [
                request.child_name,
                request.friend_name,
                request.interest,
                request.target_word,
            ]
            generated_scenes = []
            for template_scene, generated in zip(
                preview.scenes, bundle.scenes, strict=True
            ):
                scene = template_scene.model_copy(
                    update={
                        "narration": normalize_known_josa(
                            generated.narration, known_words
                        ),
                        "speak_prompt": normalize_known_josa(
                            generated.speak_prompt, known_words
                        ),
                        "expected_utterance": normalize_known_josa(
                            generated.expected_utterance, known_words
                        ),
                        "image_prompt": (
                            f"{template_scene.image_prompt} "
                            f"Scene action: {generated.visual_description}"
                        ),
                    }
                )
                if has_semantic_mismatch(
                    target_kind,
                    f"{scene.narration} {scene.expected_utterance}",
                ):
                    raise UnsafeGeneratedContent("semantic_mismatch")
                validate_scene_safety(scene, preview.difficulty)
                generated_scenes.append(scene)
            if safety_client is not None:
                try:
                    await safety_client.ensure_safe(
                        "\n".join(
                            f"{scene.narration} {scene.speak_prompt} "
                            f"{scene.expected_utterance} {scene.image_prompt}"
                            for scene in generated_scenes
                        )
                    )
                except AzureContentSafetyViolation as error:
                    raise UnsafeGeneratedContent("azure_output") from error
                except AzureContentSafetyUnavailable:
                    pass
            return generated_scenes

        bundle_used = False
        if (
            self.settings.text_enabled
            and azure_client is not None
            and hasattr(azure_client, "generate_story")
        ):
            for _ in range(2):
                try:
                    generated_scenes = await generate_validated_scenes()
                    preview = preview.model_copy(
                        update={
                            "generation_source": "azure_openai",
                            "scene": generated_scenes[0],
                            "scenes": generated_scenes,
                        }
                    )
                    break
                except (AzureOpenAIError, UnsafeGeneratedContent):
                    continue
            bundle_used = True

        if self.settings.text_enabled and azure_client is not None and not bundle_used:
            generated_copies = await asyncio.gather(
                *[
                    azure_client.generate_copy(
                        request,
                        difficulty=preview.difficulty.value,
                        scene_no=scene.scene_no,
                    )
                    for scene in preview.scenes
                ],
                return_exceptions=True,
            )
            generated_scenes = []
            azure_text_used = False
            for scene, generated in zip(preview.scenes, generated_copies, strict=True):
                if isinstance(generated, Exception):
                    generated_scenes.append(scene)
                else:
                    azure_text_used = True
                    generated_scenes.append(
                        scene.model_copy(
                            update={
                                "narration": generated.narration,
                                "speak_prompt": generated.speak_prompt,
                            }
                        )
                    )
            preview = preview.model_copy(
                update={
                    "generation_source": "azure_openai" if azure_text_used else "template",
                    "scene": generated_scenes[0],
                    "scenes": generated_scenes,
                }
            )

        images: dict[int, bytes] = {}
        if self.settings.image_enabled and azure_client is not None:
            image_semaphore = asyncio.Semaphore(2)

            async def generate_with_limit(scene):
                async with image_semaphore:
                    return await azure_client.generate_image(scene.image_prompt)

            generated_images = await asyncio.gather(
                *[
                    generate_with_limit(scene)
                    for scene in preview.scenes
                ],
                return_exceptions=True,
            )
            images = {
                scene.scene_no: result
                for scene, result in zip(preview.scenes, generated_images, strict=True)
                if isinstance(result, bytes)
            }
            failed_scenes = [
                scene
                for scene, result in zip(preview.scenes, generated_images, strict=True)
                if isinstance(result, Exception)
            ]
            for scene in failed_scenes:
                await asyncio.sleep(1)
                try:
                    images[scene.scene_no] = await azure_client.generate_image(
                        scene.image_prompt
                    )
                except Exception:
                    pass

        image_cache.remember(preview.story_id, images)
        generated_scenes = [
            scene.model_copy(
                update={
                    "image_url": (
                        f"/api/stories/{preview.story_id}/scenes/{scene.scene_no}/image"
                        if scene.scene_no in images
                        else None
                    )
                }
            )
            for scene in preview.scenes
        ]
        generated_preview = preview.model_copy(
            update={
                "scene": generated_scenes[0],
                "scenes": generated_scenes,
                "image_url": generated_scenes[0].image_url,
            }
        )
        if not self.settings.storage_enabled:
            return generated_preview

        saved_preview = generated_preview.model_copy(
            update={"storage_status": "saved"}
        )
        try:
            blob_store = self._blob_store or BlobArtifactStore(self.settings)
            await blob_store.save_artifacts(
                preview.story_id,
                saved_preview.model_dump(mode="json"),
                images,
            )
            return saved_preview
        except Exception:
            return generated_preview.model_copy(
                update={"storage_status": "failed"}
            )
