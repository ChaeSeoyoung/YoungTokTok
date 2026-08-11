import type { AdventureRequest, GeneratedStory } from "./story.types";

const themeNames = { dinosaur: "공룡", princess: "왕국", animal: "동물", space: "우주", car: "자동차", magic: "마법" };

export function generateMockStory(request: AdventureRequest): GeneratedStory {
  const level = request.learningLevel === "auto" ? (request.childAge <= 6 ? "level_1" : request.childAge <= 9 ? "level_2" : "level_3") : request.learningLevel;
  const expectedUtterance =
    level === "level_1" ? request.targetWord : level === "level_2" ? `${request.targetWord} 좋아요` : `${request.targetWord}, 천천히 함께 배워요`;
  const beats = [
    `${request.childName}와 ${request.friendName}가 ${themeNames[request.theme]} 모험을 시작했어요.`,
    `두 친구는 ${request.interest}의 발자국을 따라 반짝이는 길을 걸었어요.`,
    `그때 ${request.childName}가 ${request.targetWord}을 발견했어요!`,
    `${request.friendName}와 함께 “${request.targetWord}” 하고 또박또박 말해 보았어요.`,
    `멋지게 말하기를 마친 두 친구는 환하게 웃었답니다.`,
  ];
  return {
    storyId: `mock-${Date.now()}`,
    difficulty: level,
    generationSource: "mock",
    storageStatus: "not_configured",
    scenes: beats.map((narration, index) => ({
      id: `mock-${index + 1}`,
      sceneNumber: index + 1,
      narration,
      targetWord: request.targetWord,
      speakPrompt: "이 말을 천천히 따라 해 볼까요?",
      expectedUtterance,
      targetSentence: expectedUtterance,
    })),
  };
}
