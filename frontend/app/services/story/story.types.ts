export type Theme = "dinosaur" | "princess" | "animal" | "space" | "car" | "magic";
export type LearningLevel = "auto" | "level_1" | "level_2" | "level_3";

export interface AdventureRequest {
  childName: string;
  childAge: number;
  learningLevel: LearningLevel;
  interest: string;
  theme: Theme;
  friendName: string;
  targetWord: string;
  characterGender: "girl" | "boy";
}

export interface StoryScene {
  id: string;
  sceneNumber: number;
  narration: string;
  targetWord: string;
  speakPrompt: string;
  expectedUtterance: string;
  targetSentence: string;
  imageUrl?: string;
}

export interface RagMetadata {
  used: boolean;
  status: string;
  sources: Array<{
    id: string;
    title: string;
    category: string;
    source_url?: string | null;
  }>;
}

export interface GeneratedStory {
  storyId: string;
  difficulty: LearningLevel;
  generationSource: "template" | "azure_openai" | "mock";
  storageStatus: "not_configured" | "saved" | "failed";
  rag?: RagMetadata;
  scenes: StoryScene[];
}

export interface StoryApiResponse {
  story_id: string;
  difficulty: LearningLevel;
  generation_source: "template" | "azure_openai";
  storage_status: "not_configured" | "saved" | "failed";
  rag?: RagMetadata;
  scenes: Array<{
    scene_no: number;
    narration: string;
    target_word: string;
    speak_prompt: string;
    expected_utterance?: string;
    image_url: string | null;
  }>;
}
