import type { SpeechAssessmentResponse } from "./speech.types";

const speechBaseUrl = (process.env.NEXT_PUBLIC_SPEECH_API_BASE_URL || "http://127.0.0.1:8800").replace(/\/$/, "");
const TTS_MAX_CHARS = 190;

export type PlaybackResult = "ended" | "cancelled" | "failed";
export type SpeechSpeed = "normal" | "slow";

export interface SpeechSegment {
  text: string;
  speed: SpeechSpeed;
}

export interface SpeechPlayback {
  cancel(): void;
  finished: Promise<PlaybackResult>;
}

export type SpeechFallback = (segments: SpeechSegment[]) => SpeechPlayback;

function chunkForTts(text: string): string[] {
  const sentences = text
    .split(/(?<=[.!?])\s+|\n+/)
    .map((sentence) => sentence.trim())
    .filter(Boolean);
  const chunks: string[] = [];
  let current = "";

  for (const sentence of sentences) {
    const candidate = current ? `${current} ${sentence}` : sentence;
    if (candidate.length <= TTS_MAX_CHARS) {
      current = candidate;
      continue;
    }
    if (current) chunks.push(current);
    if (sentence.length > TTS_MAX_CHARS) {
      for (let index = 0; index < sentence.length; index += TTS_MAX_CHARS) {
        chunks.push(sentence.slice(index, index + TTS_MAX_CHARS));
      }
      current = "";
    } else {
      current = sentence;
    }
  }
  if (current) chunks.push(current);
  return chunks.length > 0 ? chunks : [text.slice(0, TTS_MAX_CHARS)];
}

async function fetchTtsBlob(text: string, speed: SpeechSpeed): Promise<Blob> {
  const url = `${speechBaseUrl}/api/v1/speech/tts?${new URLSearchParams({ text, speed })}`;
  const response = await fetch(url, { signal: AbortSignal.timeout(15000) });
  if (!response.ok) throw new Error(`TTS API 오류 (${response.status})`);
  return response.blob();
}

function playSegments(segments: SpeechSegment[], fallback: SpeechFallback): SpeechPlayback {
  let cancelled = false;
  let currentAudio: HTMLAudioElement | null = null;
  let currentUrl: string | null = null;
  let fallbackPlayback: SpeechPlayback | null = null;
  let settled = false;
  let resolveFinished!: (result: PlaybackResult) => void;
  const finished = new Promise<PlaybackResult>((resolve) => {
    resolveFinished = resolve;
  });

  function settle(result: PlaybackResult) {
    if (settled) return;
    settled = true;
    resolveFinished(result);
  }

  function releaseCurrent() {
    if (currentUrl) URL.revokeObjectURL(currentUrl);
    currentUrl = null;
    currentAudio = null;
  }

  void (async () => {
    const expanded = segments.flatMap((segment) =>
      chunkForTts(segment.text).map((text) => ({ text, speed: segment.speed })),
    );
    for (let index = 0; index < expanded.length; index += 1) {
      if (cancelled) return settle("cancelled");
      const segment = expanded[index];
      try {
        const blob = await fetchTtsBlob(segment.text, segment.speed);
        if (cancelled) return settle("cancelled");
        currentUrl = URL.createObjectURL(blob);
        currentAudio = new Audio(currentUrl);
        await new Promise<void>((resolve, reject) => {
          if (!currentAudio) return reject(new Error("오디오를 준비하지 못했습니다."));
          currentAudio.onended = () => resolve();
          currentAudio.onerror = () => reject(new Error("오디오 재생에 실패했습니다."));
          currentAudio.play().catch(reject);
        });
        releaseCurrent();
      } catch (error) {
        releaseCurrent();
        if (!cancelled) {
          console.warn("Azure TTS 재생에 실패해 브라우저 음성으로 대체합니다.", error);
          fallbackPlayback = fallback(expanded.slice(index));
          settle(await fallbackPlayback.finished);
        }
        return;
      }
    }
    settle("ended");
  })();

  return {
    finished,
    cancel() {
      cancelled = true;
      currentAudio?.pause();
      fallbackPlayback?.cancel();
      releaseCurrent();
      settle("cancelled");
    },
  };
}

export function playNarration(text: string, fallback: SpeechFallback): SpeechPlayback {
  return playSegments([{ text, speed: "normal" }], fallback);
}

export function playLearningCue(speakPrompt: string, expectedUtterance: string, fallback: SpeechFallback): SpeechPlayback {
  return playSegments(
    [
      { text: speakPrompt, speed: "normal" },
      { text: expectedUtterance, speed: "slow" },
    ],
    fallback,
  );
}

export async function assessSpeech(audio: Blob, referenceText: string): Promise<SpeechAssessmentResponse> {
  const form = new FormData();
  form.append("audio", audio, "recording.wav");
  form.append("reference_text", referenceText);
  const response = await fetch(`${speechBaseUrl}/api/v1/speech/assessments`, {
    method: "POST",
    body: form,
    signal: AbortSignal.timeout(20000),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new Error(typeof error?.detail === "string" ? error.detail : `발음 평가 API 오류 (${response.status})`);
  }
  const data = await response.json();
  return {
    noSpeech: Boolean(data.no_speech),
    assessment: data.assessment
      ? {
          recognizedText: data.assessment.recognized_text,
          pronScore: data.assessment.pron_score,
          accuracy: data.assessment.accuracy,
          fluency: data.assessment.fluency,
          completeness: data.assessment.completeness,
          words: (data.assessment.words ?? []).map((word: { word: string; accuracy_score: number | null; error_type: string | null }) => ({
            word: word.word,
            accuracyScore: word.accuracy_score,
            errorType: word.error_type,
          })),
        }
      : null,
    reaction: {
      stickers: data.reaction.stickers,
      message: data.reaction.message,
      praiseWord: data.reaction.praise_word,
      focusWord: data.reaction.focus_word,
      suggestRetry: data.reaction.suggest_retry,
    },
  };
}
