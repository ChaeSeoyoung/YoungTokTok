const apiBaseUrl = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8800"
).replace(/\/$/, "");

export interface EmotionPrediction {
  emotion: string;
  confidence: number;
  probabilities: Record<string, number>;
  faceDetected: boolean;
}

const NEGATIVE_EMOTIONS = new Set(["angry", "disgusted", "sad"]);

export function shouldOfferBreak(prediction: EmotionPrediction): boolean {
  return prediction.faceDetected && NEGATIVE_EMOTIONS.has(prediction.emotion);
}

export async function predictEmotion(image: Blob): Promise<EmotionPrediction> {
  const form = new FormData();
  form.append("file", image, "webcam.jpg");
  const response = await fetch(`${apiBaseUrl}/api/v1/emotion/predict`, {
    method: "POST",
    body: form,
    signal: AbortSignal.timeout(8000),
  });
  if (!response.ok) throw new Error(`Emotion API error (${response.status})`);

  const data = await response.json();
  return {
    emotion: String(data.emotion ?? "neutral"),
    confidence: Number(data.confidence ?? 0),
    probabilities: data.probabilities ?? {},
    faceDetected: Boolean(data.face_detected),
  };
}
