import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const ROOT = new URL("../", import.meta.url);

test("main screen routes login and signup buttons to auth pages", async () => {
  const source = await readFile(new URL("app/ui/AdventureApp.tsx", ROOT), "utf8");
  assert.match(source, /onLogin=.*\/login/);
  assert.match(source, /onSignup=.*\/signup/);
});

test("auth client uses the dedicated login API and stores the JWT", async () => {
  const source = await readFile(new URL("app/auth/auth.api.ts", ROOT), "utf8");
  assert.match(source, /NEXT_PUBLIC_AUTH_API_BASE_URL/);
  assert.match(source, /youngtoktok-auth-token-v1/);
  assert.match(source, /\/api\/login\/me/);
});

test("profile screen loads authenticated children with a sample fallback", async () => {
  const source = await readFile(new URL("app/ui/AdventureApp.tsx", ROOT), "utf8");
  assert.match(source, /getCurrentUser/);
  assert.match(source, /authChildren\.length > 0 \? authChildren : SAMPLE_CHILDREN/);
});

test("parent results require password reauthentication", async () => {
  const authApi = await readFile(new URL("app/auth/auth.api.ts", ROOT), "utf8");
  const app = await readFile(new URL("app/ui/AdventureApp.tsx", ROOT), "utf8");
  assert.match(authApi, /export async function reauthenticate/);
  assert.match(app, /ParentAccessGate/);
  assert.match(app, /parentUnlocked/);
  assert.match(app, /발음 연습 기록/);
  assert.match(app, /formatScore\(w\.accuracyScore\)/);
});

test("pronunciation results are saved to and loaded from the authenticated API", async () => {
  const authApi = await readFile(new URL("app/auth/auth.api.ts", ROOT), "utf8");
  const app = await readFile(new URL("app/ui/AdventureApp.tsx", ROOT), "utf8");
  assert.match(authApi, /savePronunciationResult/);
  assert.match(authApi, /getPronunciationResults/);
  assert.match(authApi, /\/api\/login\/pronunciation-results/);
  assert.match(app, /savePronunciationResult/);
  assert.match(app, /getPronunciationResults/);
});
