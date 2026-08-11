import assert from "node:assert/strict";
import test from "node:test";

import { toGeneratedStory } from "../app/services/story/story.adapter.ts";


function response(overrides = {}) {
  return {
    story_id: "story-1",
    difficulty: "level_2",
    generation_source: "azure_openai",
    storage_status: "not_configured",
    rag: {
      used: true,
      status: "retrieved",
      sources: [{ rule_id: "PED-01", category: "pedagogy", title: "규칙", source_title: "Review", source_url: "https://example.test" }],
    },
    scenes: [{
      scene_no: 1,
      narration: "영희는 사과의 뜻을 배웠어요.",
      target_word: "사과",
      speak_prompt: "천천히 따라 말해 볼까요?",
      expected_utterance: "사과 뜻을 배워요",
      image_url: null,
      ...overrides,
    }],
  };
}


test("keeps the speaking cue and evaluated utterance separate", () => {
  const story = toGeneratedStory(response(), "http://127.0.0.1:8800");
  const scene = story.scenes[0];

  assert.equal(scene.speakPrompt, "천천히 따라 말해 볼까요?");
  assert.equal(scene.expectedUtterance, "사과 뜻을 배워요");
  assert.equal(story.rag?.sources[0].rule_id, "PED-01");
});


test("falls back to target word for an older backend response", () => {
  const scene = toGeneratedStory(
    response({ expected_utterance: undefined }),
    "http://127.0.0.1:8800",
  ).scenes[0];

  assert.equal(scene.expectedUtterance, "사과");
});
