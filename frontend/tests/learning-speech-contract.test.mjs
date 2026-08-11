import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";


test("learning screen assesses and displays the expected utterance", async () => {
  const source = await readFile(
    new URL("../app/ui/AdventureApp.tsx", import.meta.url),
    "utf8",
  );

  assert.match(source, /assessSpeech\(blob, scene\.expectedUtterance\)/);
  assert.match(source, /scene\.expectedUtterance/);
  assert.match(source, /학습 문장 듣기/);
  assert.match(source, /🎙️ 눌러서 말하기/);
  assert.doesNotMatch(source, /“\{scene\.targetWord\}”를 따라 말해요/);
});


test("typing completion does not cancel unfinished narration", async () => {
  const source = await readFile(
    new URL("../app/ui/AdventureApp.tsx", import.meta.url),
    "utf8",
  );

  assert.doesNotMatch(source, /onDone=\{\(\) => setStage\("narrated"\)\}/);
  assert.match(source, /textFinished\s*&&\s*narrationFinished/);
  assert.match(source, /playback\.finished/);
});

test("learning cue repetition is moderately slow instead of excessively slow", async () => {
  const browserSpeech = await readFile(
    new URL("../app/services/speech/browserSpeech.ts", import.meta.url),
    "utf8",
  );
  assert.match(browserSpeech, /segment\.speed === "slow" \? 0\.88 : 0\.95/);
});
