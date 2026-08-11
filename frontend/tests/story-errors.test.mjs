import assert from "node:assert/strict";
import test from "node:test";

import {
  StoryGenerationError,
  storyErrorMessage,
} from "../app/services/story/story.errors.ts";

test("unsafe input uses the approved child-friendly message", () => {
  assert.equal(
    storyErrorMessage(new StoryGenerationError("unsafe_learning_input", "server")),
    "이 말로는 안전한 모험을 만들기 어려워요. 다른 단어로 새 모험을 시작해 볼까요?",
  );
});

test("temporary safety outage uses the approved retry message", () => {
  assert.equal(
    storyErrorMessage(new StoryGenerationError("safety_service_unavailable", "server")),
    "영톡이가 잠시 쉬고 있어요. 잠시 후 다시 모험을 만들어 볼까요?",
  );
});

test("unknown errors do not expose technical details", () => {
  assert.equal(
    storyErrorMessage(new Error("secret target and stack")),
    "영톡이가 이야기를 준비하지 못했어요. 잠시 후 다시 해볼까요?",
  );
});
