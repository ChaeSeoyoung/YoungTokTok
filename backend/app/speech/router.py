"""speech REST API — 발음 평가·참조 문장 TTS (구 Gradio 테스트 UI의 대체 — 제거 완료).

설계: docs/achieve/2026-07-18-gradio-dependency-removal.md §4.1
- 라우트는 `def`(동기) 선언 — assess_wav()가 recognize_once_async().get()으로
  스레드를 블로킹하므로, FastAPI가 스레드풀에서 실행하게 해 이벤트 루프를 지킨다
  (async def로 바꾸면 Azure 왕복 동안 서버 전체가 멈춤 — 설계 §3.3).
- SpeechConfig는 최초 요청 시 지연 초기화 후 재사용, recognizer는 요청마다 생성
  (assessment.py 동시성 규칙). import 시점에 .env를 요구하지 않아 시크릿 없이도
  /health가 뜬다 (설계 §2.4-3, 컨테이너 배포 설계와 정합).
- 무음·인식 실패는 4xx가 아니라 200 + no_speech 리액션 — 아동 UX상 정상 흐름
  (4xx면 프론트가 에러 처리로 빠져 리액션 카드를 못 그린다).
"""

import tempfile
import threading
from pathlib import Path
from typing import Literal

import soundfile as sf

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.speech.assessment import (
    NoSpeechError,
    PronunciationError,
    assess_wav,
    load_speech_config,
)
from app.speech.audio import (
    TARGET_SR,
    AudioDecodeError,
    decode_audio_int16,
    is_silence,
    to_mono_16k_int16,
)
from app.speech.constants import (
    SINGLE_SHOT_LIMIT_SECONDS,
    SLOW_RATE,
    TTS_TEXT_MAX_LENGTH,
)
from app.speech.reaction import build_no_speech_reaction, build_reaction
from app.speech.tts import TtsError, synthesize_to_wav

router = APIRouter(prefix="/api/v1/speech", tags=["speech"])

# 단발 인식 15초 × 48kHz × 16bit stereo ≈ 3MB (float32 WAV여도 ≈ 6MB) → 여유 있게 10MB.
# FastAPI/Starlette는 업로드 크기를 자동 제한하지 않으므로 직접 검사한다 (설계 §4.1).
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

_speech_config = None
_config_lock = threading.Lock()


def _get_speech_config():
    """SpeechConfig 지연 초기화 — def 라우트는 스레드풀에서 돌므로 락으로 1회 생성 보장."""
    global _speech_config
    if _speech_config is None:
        with _config_lock:
            if _speech_config is None:
                _speech_config = load_speech_config()
    return _speech_config


class Reaction(BaseModel):
    """reaction.py의 dict 그대로 — 필드 추가·개명 없음 (설계 §4.1 응답 계약)."""

    stickers: int
    message: str
    praise_word: str | None
    focus_word: str | None
    suggest_retry: bool


class WordScore(BaseModel):
    word: str
    accuracy_score: float | None
    error_type: str | None


class Assessment(BaseModel):
    recognized_text: str
    pron_score: float
    accuracy: float
    fluency: float
    completeness: float
    words: list[WordScore]


class AudioMeta(BaseModel):
    duration_seconds: float
    input_sample_rate: int
    over_single_shot_limit: bool  # 15초 초과 경고의 API 버전 (구 Gradio UI 경고 대체)


class AssessmentResponse(BaseModel):
    reaction: Reaction
    no_speech: bool
    assessment: Assessment | None
    audio: AudioMeta


def _no_speech_response(meta: AudioMeta) -> AssessmentResponse:
    return AssessmentResponse(
        reaction=Reaction(**build_no_speech_reaction()),
        no_speech=True,
        assessment=None,
        audio=meta,
    )


@router.post(
    "/assessments",
    response_model=AssessmentResponse,
    # 에러 계약을 /docs에 노출 — 본문 raise와 1:1. 무음·인식 실패는 에러가 아니라
    # 200 + no_speech이므로 여기 없다 (pytest 도입 설계 §3.5.4)
    responses={
        413: {"description": f"업로드 상한({MAX_UPLOAD_BYTES // (1024 * 1024)}MB) 초과"},
        415: {"description": "WAV(PCM)로 디코드할 수 없는 오디오"},
        502: {"description": "Azure Speech 설정·서비스 오류 (운영자용 상세 detail)"},
    },
)
def create_assessment(
    audio: UploadFile = File(description="WAV(PCM) 오디오 — 샘플레이트 임의, mono/stereo 허용"),
    reference_text: str = Form(
        min_length=1,
        description="평가 기준 문장 — scene API의 target_word를 그대로 전달",
    ),
) -> AssessmentResponse:
    """발음 평가 — 구 Gradio UI evaluate()에서 이식 (로직 동일, 표시 로직만 프론트로 분리)."""
    if audio.size is not None and audio.size > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"오디오가 너무 큽니다 (최대 {MAX_UPLOAD_BYTES // (1024 * 1024)}MB)")
    payload = audio.file.read(MAX_UPLOAD_BYTES + 1)  # size 부재 시 대비 이중 검사
    if len(payload) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"오디오가 너무 큽니다 (최대 {MAX_UPLOAD_BYTES // (1024 * 1024)}MB)")

    try:
        sr, raw = decode_audio_int16(payload)
    except AudioDecodeError as e:
        raise HTTPException(415, str(e)) from e

    data = to_mono_16k_int16(sr, raw)
    duration = len(data) / TARGET_SR
    meta = AudioMeta(
        duration_seconds=round(duration, 2),
        input_sample_rate=sr,
        over_single_shot_limit=duration > SINGLE_SHOT_LIMIT_SECONDS,
    )

    if is_silence(data):
        return _no_speech_response(meta)

    # 고정 파일명 대신 요청별 임시 파일 — 동시 요청 경쟁 상태 방지 (설계 §2.4-2)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        wav_path = Path(tmp.name)
    try:
        sf.write(wav_path, data, TARGET_SR, subtype="PCM_16")
        result = assess_wav(wav_path, reference_text, _get_speech_config())
    except NoSpeechError:
        return _no_speech_response(meta)
    except PronunciationError as e:  # 설정·서비스 오류 — 운영자용 상세 메시지 (설계 §4.1-5)
        raise HTTPException(502, str(e)) from e
    finally:
        wav_path.unlink(missing_ok=True)

    return AssessmentResponse(
        reaction=Reaction(**build_reaction(result)),
        no_speech=False,
        assessment=Assessment(**result),
        audio=meta,
    )


@router.get(
    "/tts",
    responses={502: {"description": "Azure TTS 합성 실패 (운영자용 상세 detail)"}},
)
def get_tts(
    text: str = Query(
        min_length=1,
        max_length=TTS_TEXT_MAX_LENGTH,  # 공개 TTS 프록시 남용(Azure 과금 유출) 방지 (설계 §4.1)
        description="합성할 문장 — 평가의 reference_text와 같은 문자열을 쓸 것",
    ),
    speed: Literal["normal", "slow"] = "normal",
):
    """참조 문장 듣기 — audio/wav 반환. 같은 (문장, 속도)는 tts.py 캐시가 적중한다."""
    rate = None if speed == "normal" else SLOW_RATE
    try:
        wav_path = synthesize_to_wav(text, rate=rate)
    except TtsError as e:
        raise HTTPException(502, str(e)) from e
    return FileResponse(wav_path, media_type="audio/wav")
