import { toGeneratedStory, toStoryApiRequest } from "./story.adapter";
import { STORY_REQUEST_TIMEOUT_MS } from "./story.config";
import { StoryGenerationError } from "./story.errors";
import { generateMockStory } from "./story.mock";
import { shareInFlight } from "./inflight";
import type { AdventureRequest, GeneratedStory, StoryApiResponse } from "./story.types";

// NEXT_PUBLIC_* references are inlined by `next build` — the values are baked
// into the static bundle at build time, so deploy-time env changes need a rebuild.
const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8800";
const storyPath = process.env.NEXT_PUBLIC_STORY_API_PATH || "/api/stories/preview";
const useMock = (process.env.NEXT_PUBLIC_USE_MOCK_STORY ?? "true") === "true";

export function generateStory(request: AdventureRequest): Promise<GeneratedStory> {
  const requestBody = toStoryApiRequest(request);
  return shareInFlight(JSON.stringify(requestBody), () => generateStoryOnce(request, requestBody));
}

async function generateStoryOnce(
  request: AdventureRequest,
  requestBody: ReturnType<typeof toStoryApiRequest>,
): Promise<GeneratedStory> {
  const controller = new AbortController();
  // Text generation and five image calls can take more than a minute.
  // Keep a finite guard, but do not abort a healthy Azure request prematurely.
  const timeout = window.setTimeout(() => controller.abort(), STORY_REQUEST_TIMEOUT_MS);
  try {
    const response = await fetch(`${baseUrl}${storyPath}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(requestBody),
      signal: controller.signal,
    });
    if (!response.ok) {
      const error = await response.json().catch(() => null);
      const detail = error?.detail;
      if (detail && typeof detail === "object" && !Array.isArray(detail)) {
        throw new StoryGenerationError(
          typeof detail.code === "string" ? detail.code : "api_error",
          typeof detail.message === "string" ? detail.message : `API 오류 (${response.status})`,
        );
      }
      throw new StoryGenerationError(
        "api_error",
        detail?.[0]?.msg || (typeof detail === "string" ? detail : `API 오류 (${response.status})`),
      );
    }
    return toGeneratedStory((await response.json()) as StoryApiResponse, baseUrl);
  } catch (error) {
    if (!useMock) throw error;
    console.warn("Story API failed. Using mock story.", error);
    return generateMockStory(request);
  } finally {
    window.clearTimeout(timeout);
  }
}
