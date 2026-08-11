"use client";

import { useMemo, useState, type FormEvent, type InputHTMLAttributes } from "react";
import { AuthApiError, login, signup } from "./auth.api";
import type { ChildGender, ConsentInput } from "./auth.types";

type AuthMode = "login" | "signup";

const REQUIRED_CONSENTS: Array<{ key: keyof ConsentInput; label: string }> = [
  { key: "terms_agreed", label: "서비스 이용약관에 동의합니다." },
  { key: "privacy_agreed", label: "개인정보 수집·이용에 동의합니다." },
  { key: "privacy_policy_acknowledged", label: "개인정보 처리방침을 확인했습니다." },
  { key: "voice_data_agreed", label: "아동 음성 데이터 처리 및 발음 분석에 동의합니다." },
  { key: "camera_data_agreed", label: "카메라 표정 분석과 영상 원본 미저장 정책에 동의합니다." },
  { key: "learning_data_agreed", label: "아동 학습·발달 정보 처리에 동의합니다." },
];

const initialConsents: ConsentInput = {
  terms_agreed: false,
  privacy_agreed: false,
  privacy_policy_acknowledged: false,
  voice_data_agreed: false,
  camera_data_agreed: false,
  learning_data_agreed: false,
  analytics_agreed: false,
  guardian_consent_confirmed: false,
};

function getErrorMessage(error: unknown): string {
  if (error instanceof AuthApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.";
}

function Field({ label, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label className="flex flex-col gap-1.5 text-left text-[14px] font-bold text-sub">
      {label}
      <input
        {...props}
        className="rounded-xl border-2 border-line bg-white px-4 py-3 text-[16px] font-normal text-ink outline-none transition focus:border-primary"
      />
    </label>
  );
}

function LoginForm({ initialEmail, onSignup }: { initialEmail: string; onSignup: () => void }) {
  const [email, setEmail] = useState(initialEmail);
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login({ email, password });
      window.location.assign("/profile?auth=success");
    } catch (requestError) {
      setError(getErrorMessage(requestError));
    } finally {
      setLoading(false);
    }
  }

  return (
    <form className="flex flex-col gap-4" onSubmit={submit}>
      <Field label="보호자 이메일" type="email" value={email} onChange={(event) => setEmail(event.target.value)} required />
      <Field label="비밀번호" type="password" value={password} onChange={(event) => setPassword(event.target.value)} minLength={8} required />
      {error && <p className="rounded-xl bg-red-50 px-4 py-3 text-left text-[14px] font-bold text-red-600">{error}</p>}
      <button className="rounded-2xl bg-primary px-6 py-3.5 text-[17px] font-extrabold text-white disabled:opacity-50" disabled={loading} type="submit">
        {loading ? "로그인 중..." : "로그인"}
      </button>
      <button className="text-[14px] font-bold text-primary" type="button" onClick={onSignup}>
        아직 계정이 없나요? 회원가입
      </button>
    </form>
  );
}

function SignupForm({ onComplete, onLogin }: { onComplete: (email: string) => void; onLogin: () => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [childName, setChildName] = useState("");
  const [childAge, setChildAge] = useState("7");
  const [gender, setGender] = useState<ChildGender>("undisclosed");
  const [consents, setConsents] = useState<ConsentInput>(initialConsents);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const ageNumber = Number(childAge);
  const needsGuardianConsent = Number.isInteger(ageNumber) && ageNumber < 14;
  const allRequiredChecked = useMemo(
    () => REQUIRED_CONSENTS.every(({ key }) => consents[key] === true) && (!needsGuardianConsent || consents.guardian_consent_confirmed),
    [consents, needsGuardianConsent],
  );

  function setConsent(key: keyof ConsentInput, checked: boolean) {
    setConsents((previous) => ({ ...previous, [key]: checked }));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (!allRequiredChecked) {
      setError("필수 동의 항목을 모두 확인해 주세요.");
      return;
    }
    if (!Number.isInteger(ageNumber) || ageNumber < 0 || ageNumber > 18) {
      setError("자녀 나이는 0세부터 18세 사이로 입력해 주세요.");
      return;
    }
    setLoading(true);
    try {
      await signup({ email, password, child: { name: childName, age: ageNumber, gender }, consents });
      onComplete(email);
    } catch (requestError) {
      setError(getErrorMessage(requestError));
    } finally {
      setLoading(false);
    }
  }

  return (
    <form className="flex max-h-[70vh] flex-col gap-4 overflow-y-auto pr-1" onSubmit={submit}>
      <Field label="보호자 이메일" type="email" value={email} onChange={(event) => setEmail(event.target.value)} required />
      <Field label="비밀번호 (8자 이상)" type="password" value={password} onChange={(event) => setPassword(event.target.value)} minLength={8} required />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="자녀 이름" value={childName} onChange={(event) => setChildName(event.target.value)} required />
        <Field label="자녀 나이" type="number" min={0} max={18} value={childAge} onChange={(event) => setChildAge(event.target.value)} required />
      </div>
      <label className="flex flex-col gap-1.5 text-left text-[14px] font-bold text-sub">
        자녀 성별
        <select className="rounded-xl border-2 border-line bg-white px-4 py-3 text-[16px] font-normal text-ink outline-none focus:border-primary" value={gender} onChange={(event) => setGender(event.target.value as ChildGender)}>
          <option value="male">남자</option>
          <option value="female">여자</option>
          <option value="undisclosed">성별 미선택</option>
        </select>
      </label>
      <div className="rounded-2xl border-2 border-line bg-white p-4 text-left">
        <p className="mb-3 text-[14px] font-extrabold text-ink">필수 동의 항목</p>
        <div className="flex flex-col gap-2.5">
          {REQUIRED_CONSENTS.map(({ key, label }) => (
            <label key={key} className="flex items-start gap-2 text-[13px] font-bold leading-5 text-sub">
              <input className="mt-1 accent-primary" type="checkbox" checked={consents[key] === true} onChange={(event) => setConsent(key, event.target.checked)} />
              <span>{label}</span>
            </label>
          ))}
          {needsGuardianConsent && (
            <label className="flex items-start gap-2 text-[13px] font-bold leading-5 text-sub">
              <input className="mt-1 accent-primary" type="checkbox" checked={consents.guardian_consent_confirmed} onChange={(event) => setConsent("guardian_consent_confirmed", event.target.checked)} />
              <span>만 14세 미만 아동의 법정대리인 동의를 확인했습니다.</span>
            </label>
          )}
        </div>
      </div>
      <label className="flex items-start gap-2 text-left text-[13px] font-bold leading-5 text-sub">
        <input className="mt-1 accent-primary" type="checkbox" checked={consents.analytics_agreed} onChange={(event) => setConsent("analytics_agreed", event.target.checked)} />
        <span>서비스 개선 및 AI 학습을 위한 이용 데이터 분석에 동의합니다. (선택)</span>
      </label>
      {error && <p className="rounded-xl bg-red-50 px-4 py-3 text-left text-[14px] font-bold text-red-600">{error}</p>}
      <button className="rounded-2xl bg-primary px-6 py-3.5 text-[17px] font-extrabold text-white disabled:opacity-50" disabled={loading} type="submit">
        {loading ? "가입 처리 중..." : "회원가입"}
      </button>
      <button className="text-[14px] font-bold text-primary" type="button" onClick={onLogin}>
        이미 계정이 있나요? 로그인
      </button>
    </form>
  );
}

export default function AuthPage({ initialMode = "login" }: { initialMode?: AuthMode }) {
  const [mode, setMode] = useState<AuthMode>(initialMode);
  const [emailAfterSignup, setEmailAfterSignup] = useState("");
  const [notice, setNotice] = useState("");

  function showLogin() {
    setNotice("");
    setMode("login");
  }

  function handleSignupComplete(email: string) {
    setEmailAfterSignup(email);
    setNotice("회원가입이 완료되었습니다. 입력한 이메일과 비밀번호로 로그인해 주세요.");
    setMode("login");
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-surface px-5 py-10">
      <section className="w-full max-w-[520px] rounded-[28px] border-2 border-line bg-white p-6 shadow-[0_12px_40px_rgba(0,0,0,0.08)] sm:p-9">
        <div className="mb-6 text-center">
          <button className="mb-4 text-[14px] font-bold text-sub" type="button" onClick={() => window.location.assign("/")}>← 홈으로</button>
          <h1 className="font-display text-[28px] font-extrabold text-ink">영톡톡 보호자 계정</h1>
          <p className="mt-2 text-[14px] text-sub">아이와 함께할 안전한 학습 계정을 만들어 주세요.</p>
        </div>
        <div className="mb-6 grid grid-cols-2 rounded-2xl bg-[#f4f7f7] p-1">
          {(["login", "signup"] as const).map((item) => (
            <button key={item} className={`rounded-xl px-3 py-2.5 text-[15px] font-extrabold ${mode === item ? "bg-white text-primary shadow-sm" : "text-sub"}`} type="button" onClick={() => { setNotice(""); setMode(item); }}>
              {item === "login" ? "로그인" : "회원가입"}
            </button>
          ))}
        </div>
        {notice && <p className="mb-4 rounded-xl bg-primary-soft px-4 py-3 text-[14px] font-bold text-primary-dark">{notice}</p>}
        {mode === "login" ? <LoginForm initialEmail={emailAfterSignup} onSignup={() => setMode("signup")} /> : <SignupForm onComplete={handleSignupComplete} onLogin={showLogin} />}
      </section>
    </main>
  );
}
