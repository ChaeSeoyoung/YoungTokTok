# 🗣️ 영톡톡

<p align="center">
  <img src="./docs/images/youngtoktok-logo.jpg" alt="영톡톡 로고" width="520" />
</p>

🏆 심사 및 투표 결과 1위 팀으로 선정

> **AI 동화와 감정·발음 피드백을 활용한 아동 말하기 학습 서비스**

### **"이야기 속에서 즐겁게 말하고, 자신 있게 성장해요."**

영톡톡은 아이의 이름, 관심사와 목표 단어를 반영한 맞춤형 동화를 만들고 장면별 듣기·따라 말하기 활동을 제공하는 **아동 언어치료 보조 서비스**예요.

학습 중에는 아이의 표정과 발음을 분석해 현재 상태에 맞는 피드백을 제공하고, 평가 점수 대신 칭찬과 스티커를 전달해 말하기에 대한 부담을 낮췄어요.

---

## 📌 프로젝트 소개

정부의 다양한 지원에도 불구하고 고가의 오프라인 언어치료 비용은 아동을 둔 가정에 큰 경제적 부담이 됩니다. 또한 아동의 말하기 학습은 같은 문장을 반복하는 과정에서 쉽게 흥미를 잃을 수 있고, 평가 결과가 직접 노출되면 말하기 자체를 부담스럽게 느낄 수 있어요.

> **"아이가 좋아하는 이야기 안에서 자연스럽게 말하기를 연습할 수 없을까?"**

영톡톡은 생성형 AI로 아이마다 다른 동화를 만들고, 이야기의 등장인물이 되어 목표 문장을 따라 말하도록 유도해요. 표정에서 부정적인 감정이 감지되면 잠시 쉬어 가기를 제안하고, 발음 결과는 긍정적인 보상으로 바꿔 전달해요.

단순한 반복 훈련을 **개인화된 이야기 경험**으로 전환하는 것이 영톡톡의 목표예요.

---

## 👨‍💻 Team 4

| 기여자 | 담당 영역 |
| --- | --- |
| `gunny` | 통합 백엔드, Azure 배포 및 서비스 안정화 |
| `sampython1` | AI 스토리·RAG·TTS, 로그인 및 발음 기록 연동 |
| `ChaeSeoyoung` | MediaPipe·GNN 감정 인식, 카메라 학습 흐름 |
| `sycalstain` | Next.js 프런트엔드, 발음 평가·TTS UI 연동 |
| `박정욱` | 초기 서비스 아키텍처, 프런트·백엔드 기반 설계 |
| `seokyeong-kim` | FastAPI 백엔드 구조 구축 |

---

## 🏗️ 시스템 아키텍처

[![영톡톡 시스템 아키텍처](./overall_structure.png)](https://github.com/gunnysis/tools-speech-therapy-team4/blob/feature-final-media-seoyoung/overall_structure.png)

영톡톡은 정적 웹 프런트엔드, FastAPI 통합 백엔드와 별도의 감정 추론 서버로 구성돼요. 백엔드는 Azure 기반 스토리 생성·검색·음성 서비스를 연결하고, 감정 서버는 MediaPipe 얼굴 랜드마크와 GNN 모델로 웹캠 이미지를 분석해요.

---

## 🚀 주요 기능

### 📖 맞춤형 AI 동화 생성

- 아이의 이름, 나이, 관심사와 친구 이름 반영
- 공룡·동물·우주·왕국 등 선호 테마 선택
- 연습할 목표 단어와 학습 난이도 설정
- 장면별 동화 문장과 삽화 생성
- RAG로 언어 학습 원칙과 아동 안전 가이드를 검색해 반영

### 🔊 동화 듣기 및 따라 말하기

- 한국어 TTS를 활용한 장면별 내레이션
- 목표 단어가 포함된 문장 중심의 말하기 연습
- 마이크 권한이 없어도 학습을 이어 갈 수 있는 대체 흐름
- 서버 장애 시 브라우저 TTS로 자동 전환

### 🗣️ 발음 평가

- Azure Speech Pronunciation Assessment 연동
- 브라우저 음성을 WAV로 변환해 평가 서버로 전송
- 무음과 인식 실패를 구분한 안정적인 학습 흐름
- 원점수 대신 칭찬 메시지와 스티커 제공

### 😊 실시간 감정 인식 피드백

- 웹캠 이미지에서 MediaPipe Face Mesh 랜드마크(478개) 추출
- Graph Isomorphism Network(GNN) 기반 6개 감정 분류
  (`angry`, `disgusted`, `happy`, `neutral`, `sad`, `surprised`)
- 말하기 전후 아이의 감정 상태 확인, 부정 감정 감지 시 쉬어 가기 제안
- 얼굴 미검출 시 중립 상태로 안전하게 폴백

### 🧸 아동 친화적 학습 경험

- 평가 과정에서 점수와 부정적인 표현을 아동에게 노출하지 않음
- 캐릭터의 칭찬과 보상(AR 캐릭터 마스크, 뱃지)으로 학습 동기 강화
- 마이크·카메라 권한을 독립적으로 안내
- API 오류가 발생해도 목 콘텐츠로 학습 흐름 유지

### 👪 보호자 계정 및 학습 기록

- 보호자 회원가입·로그인 및 JWT 인증
- 개인정보 동의 내역 관리
- 아동 프로필별 발음 평가 결과 저장
- 보호자 전용 화면에서 학습 결과 확인

---

## ⚙️ 기술 스택

### Frontend

- Next.js 16, React 19, TypeScript
- Tailwind CSS 4
- Web Speech API, MediaDevices API

### Backend

- Python 3.12, FastAPI, Pydantic
- SQLAlchemy Async, PostgreSQL

### AI · Speech

- Azure OpenAI (RAG 기반 맞춤형 스토리 생성)
- Azure AI Search (RAG), Azure AI Content Safety
- Azure Speech TTS, Azure Speech Pronunciation Assessment
- MediaPipe Face Mesh, TensorFlow · Keras, Spektral GNN

### Cloud · DevOps

- Azure Static Web Apps, Azure Container Apps, Azure Blob Storage
- Docker, GitHub Actions

### Methodology

- Agile / Bottom-Up Integration — 모듈 단위 개발 후 상향식 통합

---

## 🤖 AI 모델 및 서비스

### Personalized Story Generation

- 아동의 관심사와 목표 단어를 프롬프트에 반영
- RAG로 언어 학습 원칙과 아동 안전 가이드 검색
- 생성 결과에 학습 문장과 예상 발화문 포함
- AI 호출 실패 시 템플릿 스토리로 폴백

### GNN Emotion Recognition

- MediaPipe에서 얼굴 랜드마크 478개 추출
- 좌표 정규화 후 Graph Isomorphism Network에 입력
- 6개 감정(`angry`, `disgusted`, `happy`, `neutral`, `sad`, `surprised`) 분류
- 얼굴 미검출 시 중립 상태로 안전하게 폴백

---

## 📂 프로젝트 구조

```text
tools-speech-therapy-team4
│
├── tools-speech-therapy-team4-feature-final-frontend-jsy
│   ├── app                  # 화면 및 API 클라이언트
│   ├── public               # 캐릭터·정적 리소스
│   └── tests                # 프런트엔드 테스트
│
├── tools-speech-therapy-team4-feature-final-backend-jsy
│   ├── app                  # 스토리·음성·감정 API
│   ├── login_app            # 인증·발음 기록 API
│   ├── assets               # 기본 장면 이미지
│   └── tests                # 백엔드 테스트
│
├── tools-speech-therapy-team4
│   ├── python-server        # MediaPipe·GNN 감정 추론 서버
│   └── Facial-Emotion-Classification
│                            # 모델 실험 코드와 노트북
│
├── docs                     # 기능 설계 및 구현 계획
├── overall_structure.png    # 시스템 아키텍처
└── workflow.png             # 서비스 동작 흐름
```

---

## 🖥️ 실행 방법

### 1️⃣ 통합 백엔드 실행

```powershell
cd tools-speech-therapy-team4-feature-final-backend-jsy
py -3.12 -m venv .venv
.venv\Scripts\pip.exe install -r requirements.txt
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8800
```

백엔드 실행 전 `.env`에 PostgreSQL `DATABASE_URL`과 32자 이상의 `JWT_SECRET`을 설정해야 해요.

- 기본 주소: `http://127.0.0.1:8800`
- API 문서: `http://127.0.0.1:8800/docs`

### 2️⃣ 프런트엔드 실행

```bash
cd tools-speech-therapy-team4-feature-final-frontend-jsy
npm install
npm run dev
```

기본 주소: `http://localhost:3000`

### 3️⃣ 감정 추론 서버 실행

감정 서버는 Python 3.10과 `GNN_v2.keras` 모델 파일이 필요해요.

```powershell
cd tools-speech-therapy-team4\python-server
py -3.10 -m venv .venv
.venv\Scripts\pip.exe install -r requirements-server.txt
.venv\Scripts\uvicorn.exe main_v2:app --host 127.0.0.1 --port 8001
```

상세 환경 변수와 Azure 연동 방법은 [프런트엔드 README](./tools-speech-therapy-team4-feature-final-frontend-jsy/README.md)와 [백엔드 README](./tools-speech-therapy-team4-feature-final-backend-jsy/README.md)를 참고해 주세요.

---

## 🔄 서비스 동작 과정

[![영톡톡 서비스 동작 과정](./workflow.png)](https://github.com/gunnysis/tools-speech-therapy-team4/blob/feature-final-media-seoyoung/workflow.png)

### 상세 Web User Flow

![영톡톡 Web User Flow](./docs/images/youngtoktok-user-flow.jpg)

1. 보호자가 아이의 프로필과 학습 목표를 입력해요.
2. RAG로 학습·안전 지침을 검색하고 맞춤형 동화를 생성해요.
3. 아이가 장면의 내레이션을 듣고 목표 문장을 따라 말해요.
4. 말하기 전후 웹캠 이미지로 감정 상태를 확인해요.
5. 감정 상태가 좋으면 발음을 평가하고 칭찬 보상을 제공해요.
6. 부정 감정이 감지되면 휴식 또는 콘텐츠 재생성을 제안해요.
7. 학습을 계속하면 다음 장면으로, 마치면 보상 화면으로 이동해요.

---

## 🎯 기대 효과

- **가성비 높은 언어 치료 보조:** 시간과 공간 제약 없이 맞춤형 학습을 저비용으로 제공
- **이탈 없는 개인화 학습:** 아이가 좋아하는 관심사로 학습해 자발적인 지속 학습이 가능
- **말하기 학습 몰입도 향상:** 반복 훈련을 이야기 중심의 능동적인 학습으로 전환
- **아동 친화적 경험:** 감정 상태를 고려하고, 점수 노출을 최소화해 심리적 부담 완화
- **건강한 디지털 스크린 타임:** 숏폼 콘텐츠를 대체하는 안전하고 교육적인 몰입 경험 제공
- **학습 기록 관리:** 보호자가 아동의 학습 결과를 지속적으로 확인할 수 있는 기반 제공

---

## 🔮 향후 발전 방향

- 아동별 장기 학습 기록을 활용한 난이도 자동 조절
- 감정 변화 추이를 반영한 실시간 콘텐츠 분기
- 언어치료 전문가용 학습 리포트 및 대시보드 제공
- 다양한 한국어 발음 오류 유형에 대한 세부 피드백
- 감정 인식 데이터셋 확대와 모델 성능 검증
- 모바일·태블릿 환경을 고려한 접근성 및 사용성 개선

---

## 📜 안내

영톡톡은 아동의 말하기 학습과 언어치료를 돕기 위한 프로토타입으로, 전문 의료진의 진단이나 치료를 대체하지 않아요.
