import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

// `next build` (output: 'export', trailingSlash: true) emits one
// <route>/index.html per route into out/ — see
// docs/design/2026-07-21-azure-swa-deployment-operations.md §2.2, §4.3.
const OUT = new URL("../out/", import.meta.url);

async function readRoute(route) {
  const rel = route === "/" ? "index.html" : `${route.slice(1)}/index.html`;
  return readFile(new URL(rel, OUT), "utf8");
}

test("statically exports the 영톡톡 main screen", async () => {
  const html = await readRoute("/");
  assert.match(html, /<html lang="ko"/);
  assert.match(html, /<title>영톡톡 \| 오늘도 신나는 모험을 떠나요<\/title>/);
  assert.match(html, /오늘도 신나는 모험을 떠나요/);
  assert.match(html, /AI 스토리와 함께 말하기 연습을 해봐요/);
  // `app-shell` is a style-less marker class; utility classes follow it.
  assert.match(html, /class="app-shell[" ]/);
});

// Every flow screen is a real route (deep-linkable / refresh-safe), each
// re-exporting the same client app — they must all be statically exported.
test("statically exports every flow route", async () => {
  const routes = [
    "/profile",
    "/home",
    "/adventure",
    "/generating",
    "/mic-intro",
    "/mic-permission",
    "/mic-denied",
    "/learning",
    "/evaluating",
    "/sticker",
    "/reward",
    "/parent",
  ];
  for (const route of routes) {
    const html = await readRoute(route);
    assert.match(html, /class="app-shell[" ]/, `expected app shell for ${route}`);
  }
});

test("statically exports login and signup routes", async () => {
  for (const route of ["/login", "/signup"]) {
    const html = await readRoute(route);
    assert.match(html, /영톡톡 보호자 계정/, `expected auth screen for ${route}`);
  }
});

test("exports a 404 page for unknown paths", async () => {
  const html = await readFile(new URL("404.html", OUT), "utf8");
  assert.match(html, /<html lang="ko"/);
});
