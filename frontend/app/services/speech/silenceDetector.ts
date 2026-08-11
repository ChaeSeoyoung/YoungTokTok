export interface SpeechSilenceDetectorOptions {
  speechThreshold: number;
  minimumSpeechMs: number;
  silenceMs: number;
  onSilence: () => void;
}

export interface SpeechSilenceDetector {
  process(rms: number, nowMs: number): void;
}

export function createSpeechSilenceDetector(options: SpeechSilenceDetectorOptions): SpeechSilenceDetector {
  let speechCandidateAt: number | null = null;
  let speechDetected = false;
  let silenceStartedAt: number | null = null;
  let ended = false;

  return {
    process(rms, nowMs) {
      if (ended) return;

      if (rms >= options.speechThreshold) {
        silenceStartedAt = null;
        if (!speechDetected) {
          speechCandidateAt ??= nowMs;
          if (nowMs - speechCandidateAt >= options.minimumSpeechMs) speechDetected = true;
        }
        return;
      }

      speechCandidateAt = null;
      if (!speechDetected) return;
      silenceStartedAt ??= nowMs;
      if (nowMs - silenceStartedAt < options.silenceMs) return;

      ended = true;
      options.onSilence();
    },
  };
}
