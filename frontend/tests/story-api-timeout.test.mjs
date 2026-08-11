import assert from "node:assert/strict";
import test from "node:test";

import { STORY_REQUEST_TIMEOUT_MS } from "../app/services/story/story.config.ts";

test("Azure five-scene generation is allowed up to 150 seconds", () => {
  assert.equal(STORY_REQUEST_TIMEOUT_MS, 150_000);
});
