import assert from "node:assert/strict";
import test from "node:test";

import { shareInFlight } from "../app/services/story/inflight.ts";

test("shares one promise for concurrent requests with the same key", async () => {
  let calls = 0;
  let resolveTask;
  const task = () => {
    calls += 1;
    return new Promise((resolve) => { resolveTask = resolve; });
  };

  const first = shareInFlight("same-story", task);
  const second = shareInFlight("same-story", task);

  assert.strictEqual(second, first);
  assert.equal(calls, 1);
  resolveTask("done");
  assert.deepEqual(await Promise.all([first, second]), ["done", "done"]);
});

test("starts a fresh request after the previous one settles", async () => {
  let calls = 0;
  const task = async () => {
    calls += 1;
    return calls;
  };

  assert.equal(await shareInFlight("repeatable-story", task), 1);
  await Promise.resolve();
  assert.equal(await shareInFlight("repeatable-story", task), 2);
});
