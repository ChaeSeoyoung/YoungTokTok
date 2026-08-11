import assert from "node:assert/strict";
import test from "node:test";

import { createSpeechSilenceDetector } from "../app/services/speech/silenceDetector.ts";

test("does not end recording before speech is detected", () => {
  let ended = 0;
  const detector = createSpeechSilenceDetector({
    speechThreshold: 0.02,
    minimumSpeechMs: 100,
    silenceMs: 800,
    onSilence: () => { ended += 1; },
  });

  detector.process(0.001, 0);
  detector.process(0.001, 1_000);

  assert.equal(ended, 0);
});

test("ends once after sustained speech followed by silence", () => {
  let ended = 0;
  const detector = createSpeechSilenceDetector({
    speechThreshold: 0.02,
    minimumSpeechMs: 100,
    silenceMs: 800,
    onSilence: () => { ended += 1; },
  });

  detector.process(0.04, 0);
  detector.process(0.04, 120);
  detector.process(0.001, 200);
  detector.process(0.001, 1_010);
  detector.process(0.001, 2_000);

  assert.equal(ended, 1);
});

test("speech during the quiet period resets the silence timer", () => {
  let ended = 0;
  const detector = createSpeechSilenceDetector({
    speechThreshold: 0.02,
    minimumSpeechMs: 100,
    silenceMs: 800,
    onSilence: () => { ended += 1; },
  });

  detector.process(0.04, 0);
  detector.process(0.04, 120);
  detector.process(0.001, 200);
  detector.process(0.04, 700);
  detector.process(0.001, 800);
  detector.process(0.001, 1_610);

  assert.equal(ended, 1);
});
