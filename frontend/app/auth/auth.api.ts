import type { CurrentUserResponse, LoginRequest, LoginResponse, SignupRequest } from "./auth.types";
import type { SpeechAssessmentWord, StoredSpeechEvaluation } from "../services/speech/speech.types";

const authBaseUrl = (process.env.NEXT_PUBLIC_AUTH_API_BASE_URL || "http://127.0.0.1:8800").replace(/\/$/, "");
const TOKEN_KEY = "youngtoktok-auth-token-v1";

export class AuthApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "AuthApiError";
    this.status = status;
  }
}

function getErrorMessage(detail: unknown, status: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => (typeof item === "object" && item !== null && "msg" in item ? String(item.msg) : String(item)))
      .join(" ");
  }
  if (typeof detail === "object" && detail !== null && "message" in detail) {
    return String(detail.message);
  }
  return `인증 요청에 실패했습니다. (${status})`;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  const token = getAuthToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const response = await fetch(`${authBaseUrl}${path}`, { ...init, headers });
  const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
  if (!response.ok) {
    throw new AuthApiError(getErrorMessage(body?.detail, response.status), response.status);
  }
  return body as T;
}

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem(TOKEN_KEY);
}

export function setAuthToken(token: string): void {
  window.sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearAuthToken(): void {
  if (typeof window !== "undefined") window.sessionStorage.removeItem(TOKEN_KEY);
}

export async function signup(payload: SignupRequest): Promise<void> {
  await request("/api/login/signup", { method: "POST", body: JSON.stringify(payload) });
}

export async function login(payload: LoginRequest): Promise<LoginResponse> {
  const response = await request<LoginResponse>("/api/login/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  setAuthToken(response.access_token);
  return response;
}

export async function getCurrentUser(): Promise<CurrentUserResponse | null> {
  if (!getAuthToken()) return null;
  try {
    return await request<CurrentUserResponse>("/api/login/me");
  } catch (error) {
    if (error instanceof AuthApiError && error.status === 401) clearAuthToken();
    throw error;
  }
}

export async function reauthenticate(password: string): Promise<void> {
  const currentUser = await getCurrentUser();
  if (!currentUser) {
    throw new AuthApiError("보호자 페이지를 보려면 먼저 로그인해 주세요.", 401);
  }
  await login({ email: currentUser.user.email, password });
}

interface PronunciationResultResponse {
  id: string;
  child_profile_id: string;
  story_id: string;
  scene_number: number;
  target_word: string;
  narration: string;
  recorded_at: string;
  no_speech: boolean;
  assessment: null | {
    recognized_text: string;
    pron_score: number;
    accuracy: number;
    fluency: number;
    completeness: number;
    words: Array<{ word: string; accuracy_score: number | null; error_type: string | null }>;
  };
}

function toStoredEvaluation(result: PronunciationResultResponse): StoredSpeechEvaluation {
  return {
    storyId: result.story_id,
    sceneNumber: result.scene_number,
    targetWord: result.target_word,
    narration: result.narration,
    recordedAt: result.recorded_at,
    noSpeech: result.no_speech,
    assessment: result.assessment
      ? {
          recognizedText: result.assessment.recognized_text,
          pronScore: result.assessment.pron_score,
          accuracy: result.assessment.accuracy,
          fluency: result.assessment.fluency,
          completeness: result.assessment.completeness,
          words: result.assessment.words.map((word) => ({
            word: word.word,
            accuracyScore: word.accuracy_score,
            errorType: word.error_type as SpeechAssessmentWord["errorType"],
          })),
        }
      : null,
  };
}

export async function savePronunciationResult(
  childProfileId: string,
  evaluation: StoredSpeechEvaluation,
): Promise<StoredSpeechEvaluation> {
  const assessment = evaluation.assessment
    ? {
        recognized_text: evaluation.assessment.recognizedText,
        pron_score: evaluation.assessment.pronScore,
        accuracy: evaluation.assessment.accuracy,
        fluency: evaluation.assessment.fluency,
        completeness: evaluation.assessment.completeness,
        words: evaluation.assessment.words.map((word) => ({
          word: word.word,
          accuracy_score: word.accuracyScore,
          error_type: word.errorType,
        })),
      }
    : null;
  const result = await request<PronunciationResultResponse>("/api/login/pronunciation-results", {
    method: "POST",
    body: JSON.stringify({
      child_profile_id: childProfileId,
      story_id: evaluation.storyId,
      scene_number: evaluation.sceneNumber,
      target_word: evaluation.targetWord,
      narration: evaluation.narration,
      recorded_at: evaluation.recordedAt,
      no_speech: evaluation.noSpeech,
      assessment,
    }),
  });
  return toStoredEvaluation(result);
}

export async function getPronunciationResults(childProfileId?: string): Promise<StoredSpeechEvaluation[]> {
  const query = childProfileId ? `?child_profile_id=${encodeURIComponent(childProfileId)}` : "";
  const results = await request<PronunciationResultResponse[]>(`/api/login/pronunciation-results${query}`);
  return results.map(toStoredEvaluation);
}

export async function logout(): Promise<void> {
  if (!getAuthToken()) return;
  try {
    await request<{ message: string }>("/api/login/logout", { method: "POST" });
  } finally {
    clearAuthToken();
  }
}
