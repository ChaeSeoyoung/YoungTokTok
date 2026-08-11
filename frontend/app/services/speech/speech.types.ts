// Wired in LearningScreen via speech.api.ts (TTS + assessment) and wavRecorder.ts.
// Contract mirrors the feature-speech-function service (port 8800), confirmed
// 2026-07-20. That service proxies story scenes from the story-generation backend
// (port 8000) and adds these speech endpoints on top; it is not a competing story
// API. Full backend map / service contract:
// branchs/docs/2026-07-17-story-preview-to-speech-scenes-transfer.md

export interface SpeechAssessmentWord {
  word: string;
  accuracyScore: number | null;
  errorType: "None" | "Mispronunciation" | "Omission" | "Insertion" | null;
}

export interface SpeechAssessmentResult {
  recognizedText: string;
  pronScore: number;
  accuracy: number;
  fluency: number;
  completeness: number;
  words: SpeechAssessmentWord[];
}

export interface SpeechAssessmentResponse {
  noSpeech: boolean;
  assessment: SpeechAssessmentResult | null;
  reaction: {
    stickers: number;
    message: string;
    praiseWord: string | null;
    focusWord: string | null;
    suggestRetry: boolean;
  };
}

/**
 * `assess` posts audio as multipart/form-data (`audio`, `reference_text`) to
 * `POST {SPEECH_API_BASE}/api/v1/speech/assessments`. The endpoint requires
 * WAV/PCM — browser MediaRecorder output (webm/mp4) must be transcoded before
 * calling this. `no_speech: true` with `assessment: null` is a valid 200
 * response (silence), not an error. Raw scores ARE present in the payload;
 * the child UI must not surface them, and the `reaction.message` shown to
 * the child must not reveal that scoring/assessment happened at all — word
 * it as plain praise/encouragement, never as a result or grade.
 */
export interface SpeechAssessmentService {
  assess(audio: Blob, referenceText: string): Promise<SpeechAssessmentResponse>;
}

/**
 * `synthesize` fetches `GET {SPEECH_API_BASE}/api/v1/speech/tts?text=...&speed=normal|slow`,
 * which returns an `audio/wav` binary (ko-KR-SunHiNeural). Text is capped at
 * 200 chars server-side.
 */
export interface TextToSpeechService {
  synthesize(text: string, speed?: "normal" | "slow"): Promise<Blob>;
}

// What gets persisted for the parent-only evaluation view. The child screen
// never reads `assessment` — only `speech.api.ts`'s reaction (stickers/message)
// reaches the learning UI; this record exists purely for the parent section.
export interface StoredSpeechEvaluation {
  storyId: string;
  sceneNumber: number;
  targetWord: string;
  narration: string;
  recordedAt: string;
  noSpeech: boolean;
  assessment: SpeechAssessmentResult | null;
}
