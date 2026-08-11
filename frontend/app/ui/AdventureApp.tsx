"use client";

import { useEffect, useMemo, useRef, useState, type CSSProperties, type FormEvent, type ReactNode } from "react";
import { twMerge } from "tailwind-merge";
import {
  getCurrentUser,
  getPronunciationResults,
  reauthenticate,
  savePronunciationResult,
} from "../auth/auth.api";
import type { AuthChildProfile } from "../auth/auth.types";
import { generateStory } from "../services/story/story.api";
import { storyErrorMessage } from "../services/story/story.errors";
import type { AdventureRequest, GeneratedStory, LearningLevel, Theme } from "../services/story/story.types";
import { assessSpeech, playLearningCue, playNarration, type SpeechPlayback } from "../services/speech/speech.api";
import { playBrowserSpeech } from "../services/speech/browserSpeech";
import { startWavRecording } from "../services/speech/wavRecorder";
import type { StoredSpeechEvaluation } from "../services/speech/speech.types";
import { predictEmotion, shouldOfferBreak } from "../services/emotion/emotion.api";
import { captureWebcamFrame } from "../services/emotion/webcamCapture";

type Screen =
  | "main"
  | "profile"
  | "home"
  | "prep"
  | "generating"
  | "micIntro"
  | "micPermission"
  | "micDenied"
  | "learning"
  | "evaluating"
  | "sticker"
  | "parent";

const FLOW: Screen[] = ["main", "profile", "home", "prep", "generating", "micIntro", "micPermission", "learning", "evaluating", "sticker"];

const FLOW_LABEL: Record<Screen, string> = {
  main: "메인",
  profile: "프로필 선택",
  home: "Home",
  prep: "오늘의 모험 준비",
  generating: "AI 스토리 생성",
  micIntro: "마이크 권한 안내",
  micPermission: "마이크 권한 요청",
  micDenied: "권한 거부",
  learning: "Story & Learning",
  evaluating: "AI 종합 평가",
  sticker: "칭찬 스티커",
  parent: "부모용 평가",
};

const SCREEN_PATH: Record<Screen, string> = {
  main: "/",
  profile: "/profile",
  home: "/home",
  prep: "/adventure",
  generating: "/generating",
  micIntro: "/mic-intro",
  micPermission: "/mic-permission",
  micDenied: "/mic-denied",
  learning: "/learning",
  evaluating: "/evaluating",
  sticker: "/sticker",
  parent: "/parent",
};

const PATH_SCREEN: Record<string, Screen> = { "/reward": "sticker" };
for (const key of Object.keys(SCREEN_PATH)) {
  const screen = key as Screen;
  PATH_SCREEN[SCREEN_PATH[screen]] = screen;
}

const THEMES: Array<{ value: Theme; label: string; emoji: string }> = [
  { value: "dinosaur", label: "공룡", emoji: "🦕" },
  { value: "animal", label: "동물", emoji: "🐻" },
  { value: "space", label: "우주", emoji: "🚀" },
  { value: "princess", label: "왕국", emoji: "🏰" },
  { value: "magic", label: "마법", emoji: "🪄" },
  { value: "car", label: "자동차", emoji: "🚗" },
];

interface ChildProfile {
  id?: string;
  name: string;
  emoji: string;
  age: number;
  gender: "boy" | "girl";
}

const SAMPLE_CHILDREN: ChildProfile[] = [
  { name: "민준", emoji: "🦕", age: 6, gender: "boy" },
  { name: "서연", emoji: "🦋", age: 7, gender: "girl" },
  { name: "도윤", emoji: "🦖", age: 5, gender: "boy" },
];

function toChildProfile(child: AuthChildProfile): ChildProfile {
  return {
    id: child.id,
    name: child.name,
    age: child.age,
    gender: child.gender === "female" ? "girl" : "boy",
    emoji: child.gender === "female" ? "🦋" : child.gender === "male" ? "🦕" : "⭐",
  };
}

interface PrepResult {
  friendName: string;
  interest: string;
  targetWord: string;
  theme: Theme;
  learningLevel: LearningLevel;
  childAge: number;
}

const LEARNING_LEVELS: Array<{ value: LearningLevel; label: string }> = [
  { value: "auto", label: "나이에 맞게 자동" },
  { value: "level_1", label: "1단계: 짧게 따라 말하기" },
  { value: "level_2", label: "2단계: 연결된 문장과 질문" },
  { value: "level_3", label: "3단계: 원인과 결과 이해하기" },
];

// Shared centered-screen layout (old .screen-center).
const SCREEN_CENTER =
  "flex flex-1 flex-col items-center justify-center min-h-[480px] px-5 py-10 text-center animate-rise";

function go(path: string) {
  window.history.pushState({}, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

// Browser-native TTS — no backend dependency, so narration always has sound
// even when the real speech-function service isn't running.
function speakKorean(text: string) {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "ko-KR";
  // Chrome silently stops speaking ~15s into a long utterance unless the
  // synthesis queue is periodically nudged — pausing/resuming resets its
  // internal timer without audibly interrupting playback. Real Azure-
  // generated narration easily runs past 15s, which is what was cutting off.
  const keepAlive = window.setInterval(() => {
    if (!window.speechSynthesis.speaking) {
      window.clearInterval(keepAlive);
      return;
    }
    window.speechSynthesis.pause();
    window.speechSynthesis.resume();
  }, 10000);
  utterance.onend = () => window.clearInterval(keepAlive);
  utterance.onerror = () => window.clearInterval(keepAlive);
  window.speechSynthesis.speak(utterance);
}

const BTN_BASE =
  "rounded-2xl px-7 py-4 text-[17px] font-extrabold shadow-[0_4px_0_rgba(0,0,0,0.12)] transition-[transform,box-shadow] duration-120 ease-[ease] hover:enabled:-translate-y-0.5 disabled:cursor-not-allowed disabled:bg-[#cbd3da] disabled:text-white disabled:shadow-none";

const BTN_VARIANT = {
  primary: "bg-primary text-white",
  secondary: "bg-white text-ink border-2 border-line shadow-none",
  ghost: "bg-transparent text-sub shadow-none font-bold",
  yellow: "bg-secondary text-[#4a3600]",
} as const;

function Btn({
  children,
  onClick,
  variant = "primary",
  className,
  style,
  disabled,
  type = "button",
}: {
  children: ReactNode;
  onClick?: () => void;
  variant?: "primary" | "secondary" | "ghost" | "yellow";
  className?: string;
  style?: CSSProperties;
  disabled?: boolean;
  type?: "button" | "submit";
}) {
  return (
    <button
      type={type}
      disabled={disabled}
      onClick={onClick}
      style={style}
      className={twMerge(BTN_BASE, BTN_VARIANT[variant], className)}
    >
      {children}
    </button>
  );
}

function Header({
  childName,
  onLogoClick,
  onParentClick,
}: {
  childName: string;
  onLogoClick: () => void;
  onParentClick: () => void;
}) {
  return (
    <div className="flex items-center justify-between border-b border-line bg-white px-7 py-3.5 max-[520px]:px-4 max-[520px]:py-3">
      <button className="flex items-center gap-2.5" onClick={onLogoClick} aria-label="영톡톡 홈">
        <img src="/characters/logo-main-cutout.png" width={1089} height={782} className="h-8.5 w-auto object-contain" alt="영톡톡" decoding="async" />
      </button>
      <div className="flex items-center gap-3.5">
        {childName && <div className="text-[14px] font-bold text-sub">{childName}의 모험</div>}
        <button className="rounded-full px-3.5 py-2 text-[14px] font-bold text-sub opacity-55" type="button" onClick={onParentClick}>
          부모용 🔒
        </button>
      </div>
    </div>
  );
}

function StepBar({ screen, onNavigate }: { screen: Screen; onNavigate: (screen: Screen) => void }) {
  if (process.env.NODE_ENV === "production") return null;
  const idx = FLOW.indexOf(screen === "micDenied" ? "micPermission" : screen);
  return (
    <div className="flex items-center gap-1.5 overflow-x-auto border-b border-line bg-white px-5 py-2">
      {FLOW.map((s, i) => (
        <div key={s} className="flex items-center gap-1.5">
          <button
            type="button"
            className={`flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-[5px] text-[12px] font-bold ${
              i === idx ? "bg-primary text-white" : i < idx ? "bg-primary-soft text-primary-dark" : "bg-[#f4f4f4] text-sub"
            }`}
            onClick={() => onNavigate(s)}
          >
            {i + 1}. {FLOW_LABEL[s]}
          </button>
          {i < FLOW.length - 1 && <div className="h-0.5 w-3.5 shrink-0 bg-line" />}
        </div>
      ))}
    </div>
  );
}

function MainScreen({ onLogin, onSignup }: { onLogin: () => void; onSignup: () => void }) {
  return (
    <div className={SCREEN_CENTER}>
      <img src="/characters/logo-main-cutout.png" width={1089} height={782} className="mb-3.5 h-27.5 w-auto" alt="영톡톡" decoding="async" />
      <div className="mb-2 font-display text-[28px] font-extrabold text-ink">오늘도 신나는 모험을 떠나요</div>
      <div className="mb-9 text-[16px] text-sub">AI 스토리와 함께 말하기 연습을 해봐요</div>
      <div className="flex w-80 max-w-full flex-col gap-3">
        <Btn className="w-full" onClick={onLogin}>
          로그인
        </Btn>
        <Btn variant="secondary" className="w-full" onClick={onSignup}>
          회원가입
        </Btn>
      </div>
      <div className="mt-4.5 text-[12px] text-sub opacity-70">* 보호자 계정과 자녀 프로필은 안전하게 저장됩니다</div>
    </div>
  );
}

function ProfileSelectScreen({ profiles, onSelect }: { profiles: ChildProfile[]; onSelect: (profile: ChildProfile) => void }) {
  return (
    <div className={SCREEN_CENTER}>
      <div className="mb-1.5 text-[22px] font-extrabold text-ink">누구인가요?</div>
      <div className="mb-7 max-w-[360px] text-[15px] text-sub">로그인된 계정에 등록된 자녀 프로필을 선택해 주세요.</div>
      <div className="flex flex-wrap justify-center gap-4.5 max-[520px]:gap-3">
        {profiles.map((profile) => (
          <button
            key={profile.name}
            type="button"
            className="flex min-w-[120px] flex-col items-center gap-2.5 rounded-[20px] border-2 border-line bg-white px-6.5 py-5.5 transition-[transform,border-color] duration-150 ease-[ease] hover:-translate-y-[3px] hover:border-primary max-[520px]:min-w-24 max-[520px]:px-5 max-[520px]:py-4.5"
            onClick={() => onSelect(profile)}
          >
            <span className="text-[40px]">{profile.emoji}</span>
            <span className="text-[16px] font-extrabold text-ink">{profile.name}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

function HomeScreen({ childName, onStart }: { childName: string; onStart: () => void }) {
  return (
    <div className={SCREEN_CENTER}>
      <img src="/characters/pose-default-cutout.png" width={145} height={100} className="h-auto w-45" alt="" decoding="async" />
      <div className="mt-2 text-[26px] font-extrabold text-ink">안녕하세요, {childName}! 👋</div>
      <div className="mt-1.5 mb-7 text-[16px] text-sub">오늘도 신나는 모험을 떠나볼까요?</div>
      <Btn className="px-11 py-4.5 text-[20px]" onClick={onStart}>
        오늘의 모험 시작하기
      </Btn>
    </div>
  );
}

function PrepScreen({
  childName,
  childAge,
  initial,
  onLaunch,
}: {
  childName: string;
  childAge: number;
  initial: Partial<PrepResult>;
  onLaunch: (result: PrepResult) => void;
}) {
  const [age, setAge] = useState(initial.childAge ?? childAge);
  const [friend, setFriend] = useState(initial.friendName ?? "");
  const [interest, setInterest] = useState(initial.interest ?? "");
  const [targetWord, setTargetWord] = useState(initial.targetWord ?? "");
  const [theme, setTheme] = useState<Theme | null>(initial.theme ?? null);
  const [learningLevel, setLearningLevel] = useState<LearningLevel>(initial.learningLevel ?? "auto");
  const [error, setError] = useState("");

  function submit() {
    if (!theme) {
      setError("테마를 선택해 주세요.");
      return;
    }
    if (!interest.trim() || !targetWord.trim()) {
      setError("관심사와 오늘의 연습 단어를 입력해 주세요.");
      return;
    }
    if (!Number.isInteger(age) || age < 5 || age > 12) {
      setError("나이는 5~12세 사이로 입력해 주세요.");
      return;
    }
    setError("");
    onLaunch({
      friendName: friend.trim() || "친구",
      interest: interest.trim(),
      targetWord: targetWord.trim(),
      theme,
      learningLevel,
      childAge: age,
    });
  }

  return (
    <div className="mx-auto w-full max-w-[640px] animate-rise px-5 pt-9 pb-15">
      <div className="mb-6.5 flex items-center gap-3.5">
        <img src="/characters/pose-excited-cutout.png" width={166} height={110} className="h-auto w-17.5" alt="" decoding="async" />
        <div>
          <div className="text-[22px] font-extrabold text-ink">안녕, {childName}!</div>
          <div className="text-[15px] text-sub">오늘은 어떤 모험을 떠나볼까?</div>
        </div>
      </div>
      <div className="mb-5.5 text-left">
        <div className="mb-2 text-[14px] font-bold text-sub">{childName}의 나이</div>
        <input
          className="w-full rounded-[14px] border-2 border-line bg-[#fbfdfd] px-4 py-3.5 text-[16px] outline-none focus:border-primary focus:bg-white"
          type="number"
          min={5}
          max={12}
          value={age}
          onChange={(e) => setAge(Number(e.target.value))}
        />
      </div>
      <div className="mb-5.5 text-left">
        <div className="mb-2 text-[14px] font-bold text-sub">함께 모험할 친구는 누구일까? (선택)</div>
        <input
          className="w-full rounded-[14px] border-2 border-line bg-[#fbfdfd] px-4 py-3.5 text-[16px] outline-none focus:border-primary focus:bg-white"
          value={friend}
          maxLength={30}
          onChange={(e) => setFriend(e.target.value)}
          placeholder="친구 이름을 입력해요"
        />
      </div>
      <div className="mb-5.5 grid grid-cols-2 gap-3.5 text-left max-[850px]:grid-cols-1">
        <div>
          <div className="mb-2 text-[14px] font-bold text-sub">좋아하는 것은? (관심사)</div>
          <input
            className="w-full rounded-[14px] border-2 border-line bg-[#fbfdfd] px-4 py-3.5 text-[16px] outline-none focus:border-primary focus:bg-white"
            value={interest}
            maxLength={30}
            onChange={(e) => setInterest(e.target.value)}
            placeholder="예: 토끼, 기차, 별"
          />
        </div>
        <div>
          <div className="mb-2 text-[14px] font-bold text-sub">오늘의 연습 단어</div>
          <input
            className="w-full rounded-[14px] border-2 border-line bg-[#fbfdfd] px-4 py-3.5 text-[16px] outline-none focus:border-primary focus:bg-white"
            value={targetWord}
            maxLength={30}
            onChange={(e) => setTargetWord(e.target.value)}
            placeholder="예: 사과"
          />
        </div>
      </div>
      <div className="mb-5.5 text-left">
        <div className="mb-2 text-[14px] font-bold text-sub">오늘 따라가고 싶은 테마는?</div>
        <div className="mb-2 grid grid-cols-3 gap-3 max-[520px]:grid-cols-2">
          {THEMES.map((t) => (
            <button
              key={t.value}
              type="button"
              aria-pressed={theme === t.value}
              className={`rounded-2xl border-2 px-2 py-4.5 text-center transition-all duration-150 ease-[ease] ${
                theme === t.value ? "-translate-y-0.5 border-primary bg-primary-soft" : "border-line bg-white"
              }`}
              onClick={() => setTheme(t.value)}
            >
              <div className="text-[30px]">{t.emoji}</div>
              <div className="mt-1 text-[14px] font-bold text-ink">{t.label}</div>
            </button>
          ))}
        </div>
      </div>
      <div className="mb-5.5 text-left">
        <div className="mb-2 text-[14px] font-bold text-sub">학습 수준</div>
        <select className="w-full rounded-[14px] border-2 border-line bg-[#fbfdfd] px-4 py-3.5 text-[16px] outline-none focus:border-primary focus:bg-white" value={learningLevel} onChange={(e) => setLearningLevel(e.target.value as LearningLevel)}>
          {LEARNING_LEVELS.map((l) => (
            <option key={l.value} value={l.value}>
              {l.label}
            </option>
          ))}
        </select>
        <p className="mt-2.5 rounded-[14px] bg-[#fff9df] px-3.5 py-3 text-[12px] leading-[1.6] text-[#756738]">자동 수준은 5~6세 1단계, 7~9세 2단계, 10~12세 3단계로 시작해요. 필요하면 언제든 바꿀 수 있어요.</p>
      </div>
      {error && <p className="mt-1 text-[14px] font-bold text-[#d64268]">{error}</p>}
      <Btn className="mt-2 w-full" onClick={submit}>
        모험 떠나기! ✨
      </Btn>
    </div>
  );
}

function GeneratingScreen({
  childName,
  request,
  onDone,
  onFail,
}: {
  childName: string;
  request: AdventureRequest | null;
  onDone: (story: GeneratedStory) => void;
  onFail: (error: unknown) => void;
}) {
  const [pct, setPct] = useState(0);
  useEffect(() => {
    if (!request) {
      onFail(new Error("missing story request"));
      return;
    }
    let cancelled = false;
    const tick = window.setInterval(() => setPct((p) => (p < 92 ? p + 4 : p)), 140);
    generateStory(request)
      .then((generated) => {
        if (cancelled) return;
        window.clearInterval(tick);
        setPct(100);
        window.setTimeout(() => {
          if (!cancelled) onDone(generated);
        }, 400);
      })
      .catch((error) => {
        if (cancelled) return;
        window.clearInterval(tick);
        onFail(error);
      });
    return () => {
      cancelled = true;
      window.clearInterval(tick);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [request]);

  return (
    <div className={SCREEN_CENTER}>
      <div className="relative h-32.5 w-32.5">
        <div className="absolute inset-0 rounded-full border-[6px] border-line" />
        <div className="absolute inset-0 animate-spin rounded-full border-[6px] border-accent border-t-transparent" />
        <img src="/characters/pose-excited-cutout.png" width={166} height={110} className="absolute inset-0 m-auto h-auto w-19.5" alt="" decoding="async" />
      </div>
      <div className="mt-5.5 text-[20px] font-extrabold text-ink">AI 스토리 생성 중</div>
      <div className="mt-1.5 max-w-80 text-[15px] text-sub">영톡이가 {childName}와 특별한 이야기를 만들고 있어요</div>
      <div className="mt-5 h-2.5 w-70 max-w-[90vw] overflow-hidden rounded-full bg-line">
        <div className="h-full bg-accent transition-[width] duration-120 ease-linear" style={{ width: `${pct}%` }} />
      </div>
      <div className="mt-2 text-[13px] font-bold text-sub">생성 중... {pct}%</div>
    </div>
  );
}

function MicIntroScreen({ onUse, onSkip }: { onUse: () => void; onSkip: () => void }) {
  return (
    <div className={SCREEN_CENTER}>
      <img src="/characters/pose-speaking-cutout.png" width={165} height={110} className="h-auto w-37.5" alt="" decoding="async" />
      <div className="mt-3.5 text-[21px] font-extrabold text-ink">이제 목소리를 들려줄까요?</div>
      <div className="mt-1.5 mb-6.5 text-[15px] text-sub">말하기 연습을 하려면 마이크가 필요해요</div>
      <div className="flex flex-wrap justify-center gap-3">
        <Btn variant="secondary" onClick={onSkip}>
          나중에 하기
        </Btn>
        <Btn onClick={onUse}>마이크 사용하기</Btn>
      </div>
    </div>
  );
}

function MicPermissionScreen({ onAllow, onDeny }: { onAllow: () => void; onDeny: () => void }) {
  useEffect(() => {
    let cancelled = false;
    if (!navigator.mediaDevices?.getUserMedia) {
      onDeny();
      return;
    }
    void (async () => {
      try {
        const microphone = await navigator.mediaDevices.getUserMedia({ audio: true });
        microphone.getTracks().forEach((track) => track.stop());
      } catch {
        if (!cancelled) onDeny();
        return;
      }

      try {
        const camera = await navigator.mediaDevices.getUserMedia({ video: true });
        camera.getTracks().forEach((track) => track.stop());
      } catch (error) {
        console.warn("Camera permission was not granted:", error);
      }

      if (!cancelled) onAllow();
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className={SCREEN_CENTER}>
      <div className="mx-auto mb-3.5 h-11 w-11 animate-spin rounded-full border-[5px] border-line border-t-primary" />
      <div className="mt-3.5 text-[21px] font-extrabold text-ink">마이크 권한을 확인하고 있어요</div>
      <div className="mt-1.5 mb-6.5 text-[15px] text-sub">브라우저에서 마이크 사용을 허용해 주세요</div>
    </div>
  );
}

// Mic is optional everywhere else in this flow (MicIntroScreen has its own
// skip button) — a denied permission shouldn't dead-end the child here either,
// so this offers a continue-without-recording path alongside the retry.
function MicDeniedScreen({ onRetry, onContinueWithoutMic }: { onRetry: () => void; onContinueWithoutMic: () => void }) {
  return (
    <div className={SCREEN_CENTER}>
      <div className="text-[52px]">🚫🎙️</div>
      <div className="mt-3.5 text-[21px] font-extrabold text-ink">마이크 권한이 꺼져있어요</div>
      <div className="mt-1.5 mb-6.5 text-[15px] text-sub">브라우저 주소창의 자물쇠 아이콘에서 마이크 권한을 켜고 다시 시도해 주세요.</div>
      <div className="flex flex-wrap justify-center gap-3">
        <Btn variant="secondary" onClick={onContinueWithoutMic}>
          마이크 없이 계속하기
        </Btn>
        <Btn onClick={onRetry}>다시 시도</Btn>
      </div>
    </div>
  );
}

// Keyed by its text at every call site so a new scene remounts (and resets)
// this component instead of resetting state from inside the effect.
function TypedText({ text, onDone, cps = 28 }: { text: string; onDone?: () => void; cps?: number }) {
  const [shown, setShown] = useState("");
  useEffect(() => {
    let i = 0;
    const id = window.setInterval(() => {
      i += 1;
      setShown(text.slice(0, i));
      if (i >= text.length) {
        window.clearInterval(id);
        onDone?.();
      }
    }, 1000 / cps);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text]);
  return (
    <span>
      {shown}
      <span className={shown.length < text.length ? "" : "opacity-0"}>▌</span>
    </span>
  );
}

type SceneStage = "thinking" | "narrating" | "narrated" | "recording" | "checking" | "done";

const MAX_RECORDING_MS = 8000;
const DEFAULT_DONE_MESSAGE = "잘했어요! 🎉";

// One story scene's thinking->narrating->narrated->recording->checking->done
// state machine. Keyed by scene index from LearningScreen so switching
// scenes remounts this (resetting `stage` for free) instead of resetting it
// from an effect. The "따라 말하기" practice block is appended below the
// story once narration finishes instead of replacing it, so the child can
// keep referring back to the scene while practicing.
function SceneBody({
  scene,
  isLast,
  micEnabled,
  storyId,
  onNext,
  onEnableMic,
  onEvaluated,
}: {
  scene: NonNullable<GeneratedStory["scenes"][number]>;
  isLast: boolean;
  micEnabled: boolean;
  storyId: string;
  onNext: () => void;
  onEnableMic: () => Promise<boolean>;
  onEvaluated: (evaluation: StoredSpeechEvaluation) => void;
}) {
  const [stage, setStage] = useState<SceneStage>("thinking");
  const [enabling, setEnabling] = useState(false);
  const [doneMessage, setDoneMessage] = useState(DEFAULT_DONE_MESSAGE);
  const [preparingMic, setPreparingMic] = useState(false);
  const [breakPromptOpen, setBreakPromptOpen] = useState(false);
  const [stickerCount, setStickerCount] = useState(1);
  const [textFinished, setTextFinished] = useState(false);
  const [narrationFinished, setNarrationFinished] = useState(false);
  const recordingRef = useRef<{ stream: MediaStream; recorder: ReturnType<typeof startWavRecording>; timeoutId: number } | null>(null);
  const narrationPlaybackRef = useRef<SpeechPlayback | null>(null);
  const practicePlaybackRef = useRef<SpeechPlayback | null>(null);
  const visibleStage: SceneStage = stage === "narrating" && textFinished && narrationFinished ? "narrated" : stage;

  useEffect(() => {
    const t = window.setTimeout(() => setStage("narrating"), 900);
    return () => window.clearTimeout(t);
  }, []);

  useEffect(() => {
    if (stage !== "narrating") return;
    let active = true;
    const playback = playNarration(scene.narration, playBrowserSpeech);
    narrationPlaybackRef.current = playback;
    void playback.finished.then((result) => {
      if (active && (result === "ended" || result === "failed")) setNarrationFinished(true);
    });
    return () => {
      active = false;
      playback.cancel();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stage]);

  // If the child (or a navigation) leaves mid-recording, don't leave the mic
  // stream open in the background.
  useEffect(() => {
    return () => {
      const current = recordingRef.current;
      if (current) {
        current.recorder.cancel();
        current.stream.getTracks().forEach((track) => track.stop());
        window.clearTimeout(current.timeoutId);
        recordingRef.current = null;
      }
      narrationPlaybackRef.current?.cancel();
      practicePlaybackRef.current?.cancel();
    };
  }, []);

  async function startRecording() {
    if (!navigator.mediaDevices?.getUserMedia) {
      setDoneMessage(DEFAULT_DONE_MESSAGE);
      setStage("done");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = startWavRecording(stream, {
        onSilence: () => void finishRecording(),
      });
      const timeoutId = window.setTimeout(() => void finishRecording(), MAX_RECORDING_MS);
      recordingRef.current = { stream, recorder, timeoutId };
      setStage("recording");
    } catch {
      // Couldn't grab the mic this time — don't block the child on it.
      setDoneMessage(DEFAULT_DONE_MESSAGE);
      setStage("done");
    }
  }

  function startLearningCue() {
    practicePlaybackRef.current?.cancel();
    practicePlaybackRef.current = playLearningCue(scene.speakPrompt, scene.expectedUtterance, playBrowserSpeech);
  }

  async function handleSpeechStart() {
    if (preparingMic) return;
    setPreparingMic(true);
    try {
      const frame = await captureWebcamFrame();
      const prediction = await predictEmotion(frame);
      if (shouldOfferBreak(prediction)) {
        setBreakPromptOpen(true);
        return;
      }
    } catch (error) {
      console.warn("Pre-speech emotion check failed:", error);
      // 감정 확인 실패는 발화 연습을 막지 않는다.
    } finally {
      setPreparingMic(false);
    }
    await startRecording();
  }

  async function finishRecording() {
    const current = recordingRef.current;
    if (!current) return;
    recordingRef.current = null;
    window.clearTimeout(current.timeoutId);
    setStage("checking");
    const blob = await current.recorder.stop();
    current.stream.getTracks().forEach((track) => track.stop());
    try {
      const result = await assessSpeech(blob, scene.expectedUtterance);
      setDoneMessage(result.reaction.message);
      setStickerCount(result.reaction.stickers);
      onEvaluated({
        storyId,
        sceneNumber: scene.sceneNumber,
        targetWord: scene.targetWord,
        narration: scene.narration,
        recordedAt: new Date().toISOString(),
        noSpeech: result.noSpeech,
        assessment: result.assessment,
      });
    } catch (error) {
      console.warn("발음 평가 실패 — 기본 칭찬으로 진행합니다.", error);
      setDoneMessage(DEFAULT_DONE_MESSAGE);
    }
    setStage("done");
  }

  return (
    <div className="rounded-3xl border border-line bg-white p-7.5 text-center max-[520px]:p-5">
      {visibleStage === "thinking" && (
        <>
          <div className="mx-auto mb-3.5 h-11 w-11 animate-spin rounded-full border-[5px] border-line border-t-primary" />
          <div className="mb-1.5 text-[18px] font-extrabold text-ink">AI가 이 장면의 이야기를 만들고 있어요</div>
          <div className="mb-5 text-[15px] text-sub">GPT 기반 스토리 생성 결과를 불러오는 중...</div>
        </>
      )}
      {visibleStage !== "thinking" && (
        <>
          <div className="relative mb-4 flex aspect-square w-full items-center justify-center overflow-hidden rounded-2xl bg-[linear-gradient(#dff6ff_0_55%,#c9efc4_55%)]">
            {scene.imageUrl ? (
              <img src={scene.imageUrl} alt={`${scene.targetWord} 장면`} className="h-full w-full object-cover" decoding="async" />
            ) : (
              <>
                <span className="relative z-[1] text-[90px] drop-shadow-[0_10px_8px_rgba(0,0,0,0.15)]">✨</span>
                <div className="absolute -bottom-[20%] -left-[10%] -right-[10%] h-[55%] rounded-t-[50%] bg-[#74d49f]" />
              </>
            )}
          </div>
          <div className="mb-2.5 flex items-center justify-center gap-2">
            {visibleStage === "narrating" ? (
              <>
                <span>🔊</span>
                <span className="flex h-4 items-end gap-[3px]">
                  {[7, 12, 9, 14, 8].map((h, i) => (
                    <span
                      key={i}
                      className="w-[3px] animate-pulse-bar rounded-[2px] bg-accent"
                      style={{ height: h, animationDelay: `${i * 0.07}s` }}
                    />
                  ))}
                </span>
              </>
            ) : (
              <button
                type="button"
                className="rounded-full px-2 py-1 text-[13px] font-bold text-primary-dark hover:bg-primary-soft"
                onClick={() => speakKorean(scene.narration)}
              >
                🔊 다시 듣기
              </button>
            )}
          </div>
          <div className="min-h-14 rounded-[14px] border border-line bg-[#f7f5ff] px-4 py-3.5 text-left text-[16px] leading-[1.6] text-ink">
            {visibleStage === "narrating" ? (
              <TypedText key={scene.narration} text={scene.narration} onDone={() => setTextFinished(true)} />
            ) : (
              scene.narration
            )}
          </div>
        </>
      )}
      {["narrated", "recording", "checking", "done"].includes(visibleStage) && (
        <div className="mt-5 animate-rise border-t border-dashed border-line pt-5">
          <div className="mb-3 text-[18px] font-extrabold text-ink">{scene.speakPrompt}</div>
          <div className="mb-3 rounded-xl bg-primary-soft px-4 py-3 text-[17px] font-bold text-primary-dark">
            {scene.expectedUtterance}
          </div>
          <Btn variant="secondary" onClick={startLearningCue}>
            🔊 학습 문장 듣기
          </Btn>
        </div>
      )}
      {visibleStage === "narrated" && micEnabled && (
        <div className="mt-5 animate-rise border-t border-dashed border-line pt-5">
          <Btn
            variant="yellow"
            disabled={preparingMic}
            onClick={() => void handleSpeechStart()}
          >
            {preparingMic ? "마이크 준비 중" : "🎙️ 눌러서 말하기"}
          </Btn>
        </div>
      )}
      {visibleStage === "narrated" && !micEnabled && (
        <div className="mt-5 animate-rise border-t border-dashed border-line pt-5">
          <div className="mb-4 flex items-center justify-center gap-3.5 text-left">
            <img src="/characters/pose-speaking-cutout.png" width={165} height={110} className="h-auto w-14 shrink-0" alt="" decoding="async" />
            <div>
              <div className="mb-1.5 text-[18px] font-extrabold text-ink">소리 내어 말해볼까요?</div>
              <div className="mb-5 text-[15px] text-sub">“{scene.targetWord}”를 크게 말해보세요</div>
            </div>
          </div>
          <div className="flex flex-wrap justify-center gap-3">
            <Btn
              variant="secondary"
              disabled={enabling}
              onClick={async () => {
                setEnabling(true);
                await onEnableMic();
                setEnabling(false);
              }}
            >
              🎤 마이크 켜기
            </Btn>
            <Btn onClick={() => setStage("done")}>다음으로</Btn>
          </div>
        </div>
      )}
      {visibleStage === "recording" && (
        <div className="mt-5 animate-rise border-t border-dashed border-line pt-5">
          <div className="mb-1.5 text-[18px] font-extrabold text-ink">듣고 있어요...</div>
          <div className="flex h-9 items-end justify-center gap-1">
            {[14, 26, 18, 32, 20, 28, 16].map((h, i) => (
              <span
                key={i}
                className="w-1.5 animate-pulse-bar-slow rounded-[3px] bg-pink"
                style={{ height: h, animationDelay: `${i * 0.08}s` }}
              />
            ))}
          </div>
          <Btn variant="secondary" style={{ marginTop: 14 }} onClick={() => void finishRecording()}>
            그만 말하기
          </Btn>
        </div>
      )}
      {visibleStage === "checking" && (
        <div className="mt-5 animate-rise border-t border-dashed border-line pt-5">
          <div className="mx-auto mb-3.5 h-11 w-11 animate-spin rounded-full border-[5px] border-line border-t-primary" />
          <div className="text-[18px] font-extrabold text-ink">잘 들었어요, 확인하고 있어요...</div>
        </div>
      )}
      {visibleStage === "done" && (
        <div className="mt-5 animate-rise border-t border-dashed border-line pt-5">
          <div className="mb-4 flex items-center justify-center gap-3.5 text-left">
            <img src="/characters/pose-praise-cutout.png" width={160} height={85} className="h-auto w-14 shrink-0" alt="" decoding="async" />
            <div>
              <div className="mb-1.5 text-[18px] font-extrabold text-ink">{doneMessage}</div>
              <div className="mb-1 text-[15px] tracking-[2px]">{"⭐".repeat(stickerCount)}</div>
              <div className="mb-5 text-[15px] text-sub">{isLast ? "오늘의 모험을 마무리해요" : "다음 장면으로 넘어가요"}</div>
            </div>
          </div>
          <Btn onClick={onNext}>{isLast ? "모험 마무리하기 ✨" : "다음 Scene"}</Btn>
        </div>
      )}
      {breakPromptOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/35 px-5" role="presentation">
          <div
            className="w-full max-w-[420px] animate-rise rounded-3xl border-2 border-line bg-white p-7 text-center shadow-[0_12px_36px_rgba(0,0,0,0.18)]"
            role="dialog"
            aria-modal="true"
            aria-labelledby="break-prompt-title"
            aria-describedby="break-prompt-description"
          >
            <img
              src="/characters/pose-praise-cutout.png"
              width={160}
              height={85}
              className="mx-auto mb-3 h-auto w-20"
              alt=""
              decoding="async"
            />
            <div id="break-prompt-title" className="mb-2 text-[22px] font-extrabold text-ink">
              다른 주제로 넘어갈까요?
            </div>
            <div id="break-prompt-description" className="mb-6 text-[16px] leading-relaxed text-sub">
              힘들면 잠깐 쉬어도 돼요.
            </div>
            <div className="flex flex-wrap justify-center gap-3">
              <Btn
                variant="secondary"
                onClick={() => {
                  setBreakPromptOpen(false);
                  void startRecording();
                }}
              >
                계속할래요
              </Btn>
              <Btn
                onClick={() => {
                  setBreakPromptOpen(false);
                  narrationPlaybackRef.current?.cancel();
                  practicePlaybackRef.current?.cancel();
                  go("/adventure");
                }}
              >
                쉴래요
              </Btn>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function LearningScreen({
  story,
  micEnabled,
  onFinish,
  onEnableMic,
  onEvaluated,
}: {
  story: GeneratedStory | null;
  micEnabled: boolean;
  onFinish: () => void;
  onEnableMic: () => Promise<boolean>;
  onEvaluated: (evaluation: StoredSpeechEvaluation) => void;
}) {
  const [index, setIndex] = useState(0);
  const scene = story?.scenes[index];

  if (!story || !scene) {
    return (
      <div className={SCREEN_CENTER}>
        <div className="mt-5.5 text-[20px] font-extrabold text-ink">아직 준비된 이야기가 없어요.</div>
        <Btn className="mt-4" onClick={() => go("/adventure")}>
          모험 준비하기
        </Btn>
      </div>
    );
  }

  const total = story.scenes.length;
  const isLast = index + 1 >= total;

  function handleNext() {
    if (isLast) onFinish();
    else setIndex((i) => i + 1);
  }

  return (
    <div className="mx-auto w-full max-w-[600px] animate-rise px-5 pt-8 pb-14">
      <div className="mb-4.5 flex justify-center gap-2">
        {Array.from({ length: total }).map((_, i) => (
          <div
            key={i}
            className={`h-2 w-9 rounded-full ${i < index ? "bg-primary" : i === index ? "bg-accent" : "bg-line"}`}
          />
        ))}
      </div>
      <div className="mb-4.5 text-center text-[13px] font-bold text-sub">
        Scene {index + 1} / {total}
      </div>
      <SceneBody
        key={index}
        scene={scene}
        isLast={isLast}
        micEnabled={micEnabled}
        storyId={story.storyId}
        onNext={handleNext}
        onEnableMic={onEnableMic}
        onEvaluated={onEvaluated}
      />
    </div>
  );
}

// Internally this is where a pronunciation assessment would run, but the
// child must never learn that any evaluation is happening — this screen is
// deliberately worded as "getting your surprise ready", not "grading you".
function EvaluatingScreen({ onDone }: { onDone: () => void }) {
  useEffect(() => {
    const t = window.setTimeout(onDone, 1500);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return (
    <div className={SCREEN_CENTER}>
      <div className="animate-pulse-scale text-[52px]">🎁</div>
      <div className="mt-4 text-[19px] font-extrabold text-ink">영톡이가 특별한 선물을 준비하고 있어요</div>
      <div className="mt-1.5 text-[14px] text-sub">조금만 기다려 주세요!</div>
    </div>
  );
}

function StickerScreen({ targetWord, onRestart }: { targetWord: string; onRestart: () => void }) {
  return (
    <div className={twMerge(SCREEN_CENTER, "animate-pop")}>
      <div className="text-[28px] tracking-[8px] text-secondary">✦ · ★ · ✦</div>
      <img src="/characters/pose-celebrate-cutout.png" width={166} height={85} className="mt-2.5 h-auto w-42.5" alt="" decoding="async" />
      <div className="mt-2.5 text-[24px] font-extrabold text-ink">와아! 정말 잘했어요!</div>
      <div className="mt-2 mb-5 text-[15px] text-sub">칭찬 스티커를 받았어요</div>
      <div className="text-[44px]">⭐️</div>
      {targetWord && (
        <div className="mx-auto mt-5 flex max-w-70 flex-col gap-1.5 rounded-[20px] bg-[#eefaf8] p-4.5">
          <small className="text-sub">오늘 연습한 말</small>
          <strong className="text-[30px] text-primary-dark">&ldquo;{targetWord}&rdquo;</strong>
        </div>
      )}
      <Btn className="mt-6.5 px-11 py-4.5 text-[20px]" onClick={onRestart}>
        다시 모험 준비하기!
      </Btn>
    </div>
  );
}

function ParentAccessGate({ onUnlock, onBack }: { onUnlock: () => Promise<void> | void; onBack: () => void }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setChecking(true);
    try {
      await reauthenticate(password);
      await onUnlock();
    } catch (authError) {
      setError(authError instanceof Error ? authError.message : "비밀번호를 확인하지 못했습니다.");
    } finally {
      setChecking(false);
    }
  }

  return (
    <div className={SCREEN_CENTER}>
      <div className="mb-3 text-[48px]">🔒</div>
      <h1 className="text-[24px] font-extrabold text-ink">보호자 확인</h1>
      <p className="mb-6 mt-2 max-w-[360px] text-[14px] text-sub">
        아이의 상세 발음 결과를 확인하려면 보호자 계정 비밀번호를 다시 입력해 주세요.
      </p>
      <form className="flex w-full max-w-[360px] flex-col gap-3" onSubmit={submit}>
        <label className="text-left text-[14px] font-bold text-sub">
          보호자 비밀번호
          <input
            className="mt-1.5 w-full rounded-xl border-2 border-line bg-white px-4 py-3 text-[16px] text-ink outline-none focus:border-primary"
            type="password"
            value={password}
            minLength={8}
            autoComplete="current-password"
            onChange={(event) => setPassword(event.target.value)}
            required
          />
        </label>
        {error && <p className="rounded-xl bg-red-50 px-4 py-3 text-left text-[14px] font-bold text-red-600">{error}</p>}
        <Btn type="submit" disabled={checking}>{checking ? "확인 중..." : "보호자 페이지 열기"}</Btn>
        <Btn variant="ghost" onClick={onBack}>돌아가기</Btn>
      </form>
    </div>
  );
}

function formatScore(score: number | null | undefined): string {
  return typeof score === "number" && Number.isFinite(score) ? score.toFixed(0) : "-";
}

// Parent-only — raw scores are shown only after password reauthentication.
function ParentScreen({ evaluations, onBack }: { evaluations: StoredSpeechEvaluation[]; onBack: () => void }) {
  const ordered = [...evaluations].reverse();
  return (
    <div className="mx-auto w-full max-w-[720px] animate-rise px-5 pb-15 pt-7">
      <div className="mb-5">
        <button type="button" className="py-2 text-[14px] font-bold text-sub" onClick={onBack}>
          ← 돌아가기
        </button>
        <h1 className="mb-1 mt-2.5 text-[24px] font-extrabold text-ink">발음 연습 기록</h1>
        <p className="text-[14px] text-sub">아이 화면에는 표시되지 않는, 보호자용 상세 평가입니다.</p>
      </div>
      {ordered.length === 0 && <div className="py-10 text-center text-sub">아직 기록된 연습 결과가 없어요.</div>}
      <div className="flex flex-col gap-3.5">
        {ordered.map((entry, i) => (
          <div
            className="rounded-[18px] border border-line bg-white px-5 py-4.5 text-left"
            key={`${entry.storyId}-${entry.sceneNumber}-${i}`}
          >
            <div className="mb-2.5 flex flex-wrap items-center gap-2.5">
              <span className="rounded-full bg-primary px-2.5 py-1 text-[12px] font-extrabold text-white">
                Scene {entry.sceneNumber}
              </span>
              <span className="font-extrabold text-ink">“{entry.targetWord}”</span>
              <span className="ml-auto text-[12px] text-sub">{new Date(entry.recordedAt).toLocaleString("ko-KR")}</span>
            </div>
            {entry.noSpeech || !entry.assessment ? (
              <p className="text-[14px] text-sub">음성이 인식되지 않았어요 (마이크 거리·소음 등의 영향일 수 있어요).</p>
            ) : (
              <>
                <div className="mb-3 grid grid-cols-4 gap-2.5">
                  {(
                    [
                      ["종합", entry.assessment.pronScore],
                      ["정확도", entry.assessment.accuracy],
                      ["유창성", entry.assessment.fluency],
                      ["완성도", entry.assessment.completeness],
                    ] as const
                  ).map(([label, score]) => (
                    <div key={label} className="rounded-xl bg-[#f7fafa] px-1.5 py-2.5 text-center">
                      <small className="mb-0.5 block text-[11px] text-sub">{label}</small>
                      <strong className="text-[20px] text-primary-dark">{formatScore(score)}</strong>
                    </div>
                  ))}
                </div>
                <p className="mb-2.5 text-[14px] text-ink">인식된 발화: “{entry.assessment.recognizedText}”</p>
                {entry.assessment.words.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {entry.assessment.words.map((w, wi) => (
                      <span
                        key={wi}
                        className={twMerge(
                          "rounded-full px-2.5 py-1 text-[12px] font-bold",
                          w.errorType === "None" ? "bg-primary-soft text-primary-dark" : "bg-[#fff0f0] text-[#c04b4b]",
                        )}
                      >
                        {w.word} · {formatScore(w.accuracyScore)}
                      </span>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

export function AdventureApp() {
  const [path, setPath] = useState("/");
  const [profile, setProfile] = useState<ChildProfile | null>(null);
  const [authChildren, setAuthChildren] = useState<ChildProfile[]>([]);
  const [pendingRequest, setPendingRequest] = useState<AdventureRequest | null>(null);
  const [story, setStory] = useState<GeneratedStory | null>(null);
  const [evaluations, setEvaluations] = useState<StoredSpeechEvaluation[]>([]);
  const [parentUnlocked, setParentUnlocked] = useState(false);
  const [micEnabled, setMicEnabled] = useState(false);
  // Last successfully-submitted prep form values — reused so returning to
  // Prep (e.g. via "다시 모험 준비하기!") doesn't wipe what was typed before.
  const [prepDraft, setPrepDraft] = useState<Partial<PrepResult>>({});

  useEffect(() => {
    // Static hosting serves routes as /profile/ (trailingSlash) while go()
    // pushes /profile — normalize so PATH_SCREEN matches either form.
    const update = () => setPath(window.location.pathname.replace(/(.)\/+$/, "$1"));
    update();
    window.addEventListener("popstate", update);
    const saved = window.localStorage.getItem("youngtoktok-story-v2");
    if (saved) {
      try {
        // Deferred to an effect (not a lazy useState initializer) on purpose:
        // this component is SSR'd, and localStorage doesn't exist on the
        // server, so the initial render must stay deterministic (null) on
        // both sides and only pick up the saved story after mount.
        // eslint-disable-next-line react-hooks/set-state-in-effect
        setStory(JSON.parse(saved));
      } catch {
        window.localStorage.removeItem("youngtoktok-story-v2");
      }
    }
    const savedEvaluations = window.localStorage.getItem("youngtoktok-evaluations-v1");
    if (savedEvaluations) {
      try {
        setEvaluations(JSON.parse(savedEvaluations));
      } catch {
        window.localStorage.removeItem("youngtoktok-evaluations-v1");
      }
    }
    let authCancelled = false;
    getCurrentUser()
      .then((currentUser) => {
        if (!authCancelled && currentUser) {
          setAuthChildren(currentUser.children.map(toChildProfile));
        }
      })
      .catch(() => {
        if (!authCancelled) setAuthChildren([]);
      });
    return () => {
      authCancelled = true;
      window.removeEventListener("popstate", update);
    };
  }, []);

  const screen = useMemo<Screen>(() => PATH_SCREEN[path] ?? "main", [path]);
  const childName = profile?.name ?? "";
  const childAge = profile?.age ?? 7;
  const visibleProfiles = authChildren.length > 0 ? authChildren : SAMPLE_CHILDREN;

  function selectProfile(p: ChildProfile) {
    setProfile(p);
    go("/home");
  }

  function launchPrep(result: PrepResult) {
    if (!profile) {
      go("/profile");
      return;
    }
    setPrepDraft(result);
    setPendingRequest({
      childName: profile.name,
      childAge: result.childAge,
      learningLevel: result.learningLevel,
      interest: result.interest,
      theme: result.theme,
      friendName: result.friendName,
      targetWord: result.targetWord,
      characterGender: profile.gender,
    });
    go("/generating");
  }

  function handleStoryReady(generated: GeneratedStory) {
    setStory(generated);
    window.localStorage.setItem("youngtoktok-story-v2", JSON.stringify(generated));
    go("/mic-intro");
  }

  function handleGenerateFail(error: unknown) {
    alert(storyErrorMessage(error));
    go("/adventure");
  }

  async function requestMic() {
    if (!navigator.mediaDevices?.getUserMedia) return false;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach((track) => track.stop());
      setMicEnabled(true);
      return true;
    } catch {
      return false;
    }
  }

  function handleEvaluated(evaluation: StoredSpeechEvaluation) {
    setEvaluations((prev) => {
      const next = [...prev, evaluation];
      window.localStorage.setItem("youngtoktok-evaluations-v1", JSON.stringify(next));
      return next;
    });
    if (profile?.id) {
      void savePronunciationResult(profile.id, evaluation).catch((error) => {
        console.warn("발음 결과 DB 저장에 실패해 브라우저 기록을 유지합니다.", error);
      });
    }
  }

  async function unlockParentResults() {
    if (profile?.id) {
      try {
        const remote = await getPronunciationResults(profile.id);
        setEvaluations((local) => {
          const merged = [...remote];
          const keys = new Set(remote.map((item) => `${item.storyId}:${item.sceneNumber}:${item.recordedAt}`));
          for (const item of local) {
            const key = `${item.storyId}:${item.sceneNumber}:${item.recordedAt}`;
            if (!keys.has(key)) merged.push(item);
          }
          window.localStorage.setItem("youngtoktok-evaluations-v1", JSON.stringify(merged));
          return merged;
        });
      } catch (error) {
        console.warn("DB 기록을 불러오지 못해 이 브라우저의 기록을 표시합니다.", error);
      }
    }
    setParentUnlocked(true);
  }

  // `app-shell` carries no styles — kept as an SSR marker asserted by tests/static-export.test.mjs
  return (
    <div className="app-shell flex min-h-screen flex-col bg-surface bg-[radial-gradient(circle_at_13%_10%,rgba(18,199,194,0.08),transparent_26%),radial-gradient(circle_at_92%_6%,rgba(255,201,60,0.1),transparent_26%)]">
      <Header
        childName={screen === "main" || screen === "profile" ? "" : childName}
        onLogoClick={() => go(childName ? "/home" : "/")}
        onParentClick={() => {
          setParentUnlocked(false);
          go("/parent");
        }}
      />
      <StepBar screen={screen} onNavigate={(s) => go(SCREEN_PATH[s])} />
      <div className="flex flex-1">
        {screen === "main" && (
          <MainScreen
            onLogin={() => window.location.assign("/login")}
            onSignup={() => window.location.assign("/signup")}
          />
        )}
        {screen === "profile" && <ProfileSelectScreen profiles={visibleProfiles} onSelect={selectProfile} />}
        {screen === "home" && <HomeScreen childName={childName} onStart={() => go("/adventure")} />}
        {screen === "prep" && (
          <PrepScreen childName={childName} childAge={childAge} initial={prepDraft} onLaunch={launchPrep} />
        )}
        {screen === "generating" && (
          <GeneratingScreen childName={childName} request={pendingRequest} onDone={handleStoryReady} onFail={handleGenerateFail} />
        )}
        {screen === "micIntro" && (
          <MicIntroScreen
            onUse={() => go("/mic-permission")}
            onSkip={() => {
              setMicEnabled(false);
              go("/learning");
            }}
          />
        )}
        {screen === "micPermission" && (
          <MicPermissionScreen
            onAllow={() => {
              setMicEnabled(true);
              go("/learning");
            }}
            onDeny={() => go("/mic-denied")}
          />
        )}
        {screen === "micDenied" && (
          <MicDeniedScreen
            onRetry={() => go("/mic-permission")}
            onContinueWithoutMic={() => {
              setMicEnabled(false);
              go("/learning");
            }}
          />
        )}
        {screen === "learning" && (
          <LearningScreen
            story={story}
            micEnabled={micEnabled}
            onFinish={() => go("/evaluating")}
            onEnableMic={requestMic}
            onEvaluated={handleEvaluated}
          />
        )}
        {screen === "evaluating" && <EvaluatingScreen onDone={() => go("/sticker")} />}
        {screen === "parent" && !parentUnlocked && (
          <ParentAccessGate
            onUnlock={unlockParentResults}
            onBack={() => go(childName ? "/home" : "/")}
          />
        )}
        {screen === "parent" && parentUnlocked && (
          <ParentScreen
            evaluations={evaluations}
            onBack={() => {
              setParentUnlocked(false);
              go(childName ? "/home" : "/");
            }}
          />
        )}
        {screen === "sticker" && (
          <StickerScreen targetWord={pendingRequest?.targetWord ?? story?.scenes[0]?.targetWord ?? ""} onRestart={() => go("/adventure")} />
        )}
      </div>
    </div>
  );
}
