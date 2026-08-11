import type { AdventureRequest, GeneratedStory, StoryApiResponse } from "./story.types";

export function toStoryApiRequest(request: AdventureRequest) {
  return {
    child_name: request.childName,
    child_age: request.childAge,
    learning_level: request.learningLevel,
    interest: request.interest,
    theme: request.theme,
    friend_name: request.friendName,
    target_word: request.targetWord,
    character_gender: request.characterGender,
  };
}

// /api/stories/preview returns scene image_url as a path relative to the
// backend (e.g. "/api/stories/{id}/scenes/1/image"), not the frontend
// origin — resolve it against the backend's own base URL, or the image
// 404s against whatever origin the frontend happens to be served from.
function resolveImageUrl(imageUrl: string | null, apiBaseUrl: string): string | undefined {
  if (!imageUrl) return undefined;
  if (/^https?:\/\//.test(imageUrl)) return imageUrl;
  return `${apiBaseUrl.replace(/\/$/, "")}${imageUrl}`;
}

export function toGeneratedStory(response: StoryApiResponse, apiBaseUrl: string): GeneratedStory {
  if (!response.story_id || !Array.isArray(response.scenes) || response.scenes.length === 0) {
    throw new Error("스토리 응답 형식이 올바르지 않습니다.");
  }
  return {
    storyId: response.story_id,
    difficulty: response.difficulty,
    generationSource: response.generation_source,
    storageStatus: response.storage_status,
    rag: response.rag,
    scenes: response.scenes.map((scene) => ({
      id: `${response.story_id}-${scene.scene_no}`,
      sceneNumber: scene.scene_no,
      narration: scene.narration,
      targetWord: scene.target_word,
      speakPrompt: scene.speak_prompt,
      expectedUtterance: scene.expected_utterance ?? scene.target_word,
      targetSentence: scene.expected_utterance ?? scene.target_word,
      imageUrl: resolveImageUrl(scene.image_url, apiBaseUrl),
    })),
  };
}
