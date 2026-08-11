import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const sourceUrl = new URL("../app/ui/AdventureApp.tsx", import.meta.url);

test("speech button checks one webcam frame before recording", async () => {
  const source = await readFile(sourceUrl, "utf8");

  assert.match(source, /async function handleSpeechStart/);
  assert.match(source, /const frame = await captureWebcamFrame\(\)/);
  assert.match(source, /const prediction = await predictEmotion\(frame\)/);
  assert.match(source, /if \(shouldOfferBreak\(prediction\)\)/);
  assert.match(source, /setBreakPromptOpen\(true\)/);
  assert.match(source, /onClick=\{\(\) => void handleSpeechStart\(\)\}/);
});

test("emotion failure is observable and falls through to recording", async () => {
  const source = await readFile(sourceUrl, "utf8");

  assert.match(source, /console\.warn\("Pre-speech emotion check failed:", error\)/);
  assert.match(source, /await startRecording\(\)/);
});

test("media preparation requests camera as well as microphone", async () => {
  const source = await readFile(sourceUrl, "utf8");

  assert.match(source, /getUserMedia\(\{ audio: true \}\)/);
  assert.match(source, /getUserMedia\(\{ video: true \}\)/);
});

test("negative emotion prompt returns to adventure or continues", async () => {
  const source = await readFile(sourceUrl, "utf8");

  assert.match(source, /go\("\/adventure"\)/);
  assert.match(source, /setBreakPromptOpen\(false\)/);
});
