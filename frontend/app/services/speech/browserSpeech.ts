import type { PlaybackResult, SpeechPlayback, SpeechSegment } from "./speech.api";

/** Azure TTS를 사용할 수 없을 때 브라우저의 한국어 음성으로 이어서 재생한다. */
export function playBrowserSpeech(segments: SpeechSegment[]): SpeechPlayback {
  let cancelled = false;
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

  if (typeof window === "undefined" || !("speechSynthesis" in window)) {
    settle("failed");
    return { finished, cancel: () => undefined };
  }

  let index = 0;
  function playNext() {
    if (cancelled) return settle("cancelled");
    const segment = segments[index++];
    if (!segment) return settle("ended");

    const utterance = new SpeechSynthesisUtterance(segment.text);
    utterance.lang = "ko-KR";
    utterance.rate = segment.speed === "slow" ? 0.88 : 0.95;
    utterance.onend = playNext;
    utterance.onerror = () => settle(cancelled ? "cancelled" : "failed");
    window.speechSynthesis.speak(utterance);
  }

  window.speechSynthesis.cancel();
  playNext();
  return {
    finished,
    cancel() {
      cancelled = true;
      window.speechSynthesis.cancel();
      settle("cancelled");
    },
  };
}
