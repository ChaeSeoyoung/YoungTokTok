import { createSpeechSilenceDetector } from "./silenceDetector";

// Records raw PCM from a MediaStream and encodes it as a WAV blob.
//
// Why not MediaRecorder: the speech-function backend decodes uploads with
// libsndfile, which reads WAV (and, incidentally, some FLAC/OGG) but not the
// webm/opus (or mp4/aac) containers MediaRecorder produces in every current
// browser — an upload in that format is rejected with 415. Capturing PCM via
// the Web Audio API and writing our own WAV header sidesteps that entirely,
// and the backend already resamples whatever native sample rate we hand it,
// so no client-side resampling is needed.

export interface WavRecorderHandle {
  stop(): Promise<Blob>;
  cancel(): void;
}

export interface WavRecorderOptions {
  onSilence?: () => void;
}

export function startWavRecording(stream: MediaStream, options: WavRecorderOptions = {}): WavRecorderHandle {
  const AudioContextCtor = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  const audioContext = new AudioContextCtor();
  const source = audioContext.createMediaStreamSource(stream);
  // ScriptProcessorNode is deprecated but still universally supported and
  // far simpler here than shipping a separate AudioWorklet module file.
  const processor = audioContext.createScriptProcessor(4096, 1, 1);
  // Routing straight to destination would play the mic back through the
  // speakers (echo) — a zero-gain node keeps the graph "live" (some engines
  // only fire onaudioprocess while the chain reaches an active destination)
  // without making any of it audible.
  const silentGain = audioContext.createGain();
  silentGain.gain.value = 0;

  const chunks: Float32Array[] = [];
  let stopped = false;
  const silenceDetector = options.onSilence
    ? createSpeechSilenceDetector({
        speechThreshold: 0.02,
        minimumSpeechMs: 160,
        silenceMs: 900,
        onSilence: options.onSilence,
      })
    : null;

  processor.onaudioprocess = (event) => {
    if (stopped) return;
    const samples = new Float32Array(event.inputBuffer.getChannelData(0));
    chunks.push(samples);
    if (silenceDetector) {
      let squareSum = 0;
      for (const sample of samples) squareSum += sample * sample;
      silenceDetector.process(Math.sqrt(squareSum / samples.length), audioContext.currentTime * 1_000);
    }
  };

  source.connect(processor);
  processor.connect(silentGain);
  silentGain.connect(audioContext.destination);

  function teardown() {
    if (stopped) return;
    stopped = true;
    processor.disconnect();
    source.disconnect();
    silentGain.disconnect();
    void audioContext.close();
  }

  return {
    async stop() {
      teardown();
      const merged = mergeFloat32(chunks);
      return encodeWav(merged, audioContext.sampleRate);
    },
    cancel() {
      teardown();
    },
  };
}

function mergeFloat32(chunks: Float32Array[]): Float32Array {
  const total = chunks.reduce((sum, chunk) => sum + chunk.length, 0);
  const out = new Float32Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    out.set(chunk, offset);
    offset += chunk.length;
  }
  return out;
}

function encodeWav(samples: Float32Array, sampleRate: number): Blob {
  const bytesPerSample = 2;
  const dataSize = samples.length * bytesPerSample;
  const buffer = new ArrayBuffer(44 + dataSize);
  const view = new DataView(buffer);

  function writeString(offset: number, text: string) {
    for (let i = 0; i < text.length; i += 1) view.setUint8(offset + i, text.charCodeAt(i));
  }

  writeString(0, "RIFF");
  view.setUint32(4, 36 + dataSize, true);
  writeString(8, "WAVE");
  writeString(12, "fmt ");
  view.setUint32(16, 16, true); // PCM fmt chunk size
  view.setUint16(20, 1, true); // format = PCM
  view.setUint16(22, 1, true); // channels = mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * bytesPerSample, true); // byte rate
  view.setUint16(32, bytesPerSample, true); // block align
  view.setUint16(34, 16, true); // bits per sample
  writeString(36, "data");
  view.setUint32(40, dataSize, true);

  let offset = 44;
  for (let i = 0; i < samples.length; i += 1) {
    const clamped = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
    offset += 2;
  }

  return new Blob([buffer], { type: "audio/wav" });
}
