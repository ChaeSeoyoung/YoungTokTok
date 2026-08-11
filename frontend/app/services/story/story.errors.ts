export class StoryGenerationError extends Error {
  readonly code: string;

  constructor(code: string, message: string) {
    super(message);
    this.name = "StoryGenerationError";
    this.code = code;
  }
}

const CHILD_MESSAGES: Record<string, string> = {
  unsafe_learning_input:
    "이 말로는 안전한 모험을 만들기 어려워요. 다른 단어로 새 모험을 시작해 볼까요?",
  safety_service_unavailable:
    "영톡이가 잠시 쉬고 있어요. 잠시 후 다시 모험을 만들어 볼까요?",
};

export function storyErrorMessage(error: unknown): string {
  if (error instanceof StoryGenerationError && CHILD_MESSAGES[error.code]) {
    return CHILD_MESSAGES[error.code];
  }
  return "영톡이가 이야기를 준비하지 못했어요. 잠시 후 다시 해볼까요?";
}
