import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

test("story API defaults to the local backend port", async () => {
  const source = await readFile(
    new URL("../app/services/story/story.api.ts", import.meta.url),
    "utf8",
  );

  assert.match(source, /http:\/\/127\.0\.0\.1:8800/);
  assert.doesNotMatch(source, /http:\/\/127\.0\.0\.1:8000/);
});
