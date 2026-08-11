"""speech REST API 테스트 — Gradio 대체 API의 계약 검증 (제거 설계 §5).

실행: .venv\\Scripts\\python.exe -m pytest tests\\test_speech_api.py

Azure 호출(assess_wav·synthesize_to_wav)과 SpeechConfig는 unittest.mock으로 대체 —
네트워크·시크릿(.env) 없이 계약만 검증한다 (gradio 제거로 import 시점 .env 요구가
사라짐 — SpeechConfig는 라우터의 지연 초기화뿐).
"""

import io
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from app.main import app
from app.speech.constants import SLOW_RATE, TTS_TEXT_MAX_LENGTH

client = TestClient(app)

ASSESS_URL = "/api/v1/speech/assessments"
TTS_URL = "/api/v1/speech/tts"

# assess_wav() 반환 계약 그대로 (assessment.py docstring)
FAKE_RESULT = {
    "recognized_text": "우리팀은 4팀이야",
    "accuracy": 90.0,
    "fluency": 85.0,
    "completeness": 100.0,
    "pron_score": 87.0,
    "words": [
        {"word": "우리팀은", "accuracy_score": 92.0, "error_type": "None"},
        {"word": "4팀이야", "accuracy_score": 81.0, "error_type": "None"},
    ],
}

REACTION_FIELDS = {"stickers", "message", "praise_word", "focus_word", "suggest_retry"}


def _wav_bytes(
    sr: int = 16_000,
    seconds: float = 1.0,
    amplitude: int = 10_000,
    channels: int = 1,
    subtype: str = "PCM_16",
) -> bytes:
    """사인파 WAV 바이트 생성 — amplitude는 int16 스케일로 지정."""
    t = np.linspace(0, seconds, int(sr * seconds), endpoint=False)
    wave = np.sin(2 * np.pi * 440 * t)
    if subtype == "PCM_16":
        data = (wave * amplitude).astype(np.int16)
    else:  # FLOAT: [-1, 1] 정규화 스케일 (float32 WAV)
        data = (wave * (amplitude / 32767)).astype(np.float32)
    if channels == 2:
        data = np.column_stack([data, data])
    buf = io.BytesIO()
    sf.write(buf, data, sr, format="WAV", subtype=subtype)
    return buf.getvalue()


def _post_assess(wav: bytes, reference_text: str | None = "우리팀은 4팀이야"):
    data = {} if reference_text is None else {"reference_text": reference_text}
    return client.post(
        ASSESS_URL, files={"audio": ("rec.wav", wav, "audio/wav")}, data=data
    )


def test_assessment_contract():
    """정상 WAV → 200 + 응답 계약 필드 전부 (설계 §4.1 응답 JSON)."""
    with (
        patch("app.speech.router.assess_wav", return_value=FAKE_RESULT) as m,
        patch("app.speech.router._get_speech_config", return_value=None),
    ):
        res = _post_assess(_wav_bytes())
    assert res.status_code == 200, res.text
    body = res.json()
    assert set(body) == {"reaction", "no_speech", "assessment", "audio"}
    assert set(body["reaction"]) == REACTION_FIELDS
    assert body["no_speech"] is False
    assert body["assessment"]["pron_score"] == 87.0
    assert body["assessment"]["words"][0]["word"] == "우리팀은"
    assert body["audio"]["input_sample_rate"] == 16_000
    assert abs(body["audio"]["duration_seconds"] - 1.0) < 0.05
    assert body["audio"]["over_single_shot_limit"] is False
    assert m.call_args.args[1] == "우리팀은 4팀이야"  # reference_text가 그대로 전달됨


def test_float32_stereo_48k_same_verdict():
    """[회귀] float32·48kHz·stereo WAV도 무음 판정되지 않아야 함 (설계 §4.1 dtype 함정).

    dtype="int16" 없이 기본 float로 읽으면 peak ≤ 1 < SILENCE_PEAK라 전부 무음이 된다.
    """
    wav = _wav_bytes(sr=48_000, channels=2, subtype="FLOAT")
    with (
        patch("app.speech.router.assess_wav", return_value=FAKE_RESULT) as m,
        patch("app.speech.router._get_speech_config", return_value=None),
    ):
        res = _post_assess(wav)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["no_speech"] is False, "float WAV가 무음 판정됨 — dtype 함정 회귀"
    assert m.called
    assert body["audio"]["input_sample_rate"] == 48_000


def test_full_scale_negative_not_silence():
    """[회귀] 전 샘플 -32768(풀스케일 음수) WAV가 무음 판정되면 안 됨.

    np.abs는 int16 -32768에서 오버플로(-32768 유지)하므로 peak 계산이
    무너진다 — is_silence의 Python int 승격 비교 회귀 테스트 (2026-07-19).
    """
    data = np.full(16_000, -32768, dtype=np.int16)  # 1초, 최대 음수 진폭
    buf = io.BytesIO()
    sf.write(buf, data, 16_000, format="WAV", subtype="PCM_16")
    with (
        patch("app.speech.router.assess_wav", return_value=FAKE_RESULT) as m,
        patch("app.speech.router._get_speech_config", return_value=None),
    ):
        res = _post_assess(buf.getvalue())
    assert res.status_code == 200, res.text
    assert res.json()["no_speech"] is False, "풀스케일 음수가 무음 판정됨 — abs 오버플로 회귀"
    assert m.called


def test_silent_wav_no_speech():
    """무음 WAV → 200 + no_speech 리액션, Azure 미호출 (설계 §4.1-3: 4xx 아님)."""
    with patch("app.speech.router.assess_wav") as m:
        res = _post_assess(_wav_bytes(amplitude=0))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["no_speech"] is True
    assert body["assessment"] is None
    assert body["reaction"]["stickers"] == 1  # 시도 보상
    assert body["reaction"]["suggest_retry"] is True
    assert not m.called


def test_azure_no_speech_maps_to_reaction():
    """Azure가 NoSpeechError를 던져도 200 + no_speech 리액션 (설계 §4.1-3)."""
    from app.speech.assessment import NoSpeechError

    with (
        patch("app.speech.router.assess_wav", side_effect=NoSpeechError("no match")),
        patch("app.speech.router._get_speech_config", return_value=None),
    ):
        res = _post_assess(_wav_bytes())
    assert res.status_code == 200, res.text
    assert res.json()["no_speech"] is True


def test_pronunciation_error_502():
    """설정·서비스 오류 → 502 + 운영자용 상세 (설계 §4.1-5)."""
    from app.speech.assessment import PronunciationError

    with (
        patch("app.speech.router.assess_wav", side_effect=PronunciationError("서비스 오류")),
        patch("app.speech.router._get_speech_config", return_value=None),
    ):
        res = _post_assess(_wav_bytes())
    assert res.status_code == 502, res.text
    assert "서비스 오류" in res.json()["detail"]


def test_missing_credentials_502():
    """자격 증명 누락(.env 없음)도 500 크래시가 아니라 502 — 지연 초기화가 try 안에
    있어야 한다는 계약의 회귀 테스트."""
    from app.speech.assessment import PronunciationError

    with patch(
        "app.speech.router._get_speech_config",
        side_effect=PronunciationError("FOUNDRY_KEY 또는 REGION을 찾지 못했습니다"),
    ):
        res = _post_assess(_wav_bytes())
    assert res.status_code == 502, res.text
    assert "FOUNDRY_KEY" in res.json()["detail"]


def test_not_wav_415():
    """webm 등 비지원 바이트 → 415 (설계 §4.1-1)."""
    webm_magic = b"\x1a\x45\xdf\xa3" + b"\x00" * 64  # EBML 헤더 흉내
    res = _post_assess(webm_magic)
    assert res.status_code == 415, res.text


def test_missing_reference_text_422():
    """reference_text 누락 → 422 (필수 Form — 기본값에 의존하지 않음, 설계 §4.1)."""
    res = _post_assess(_wav_bytes(), reference_text=None)
    assert res.status_code == 422, res.text


def test_too_large_413():
    """10MB 초과 업로드 → 413 (설계 §4.1 업로드 상한)."""
    big = b"RIFF" + b"\x00" * (10 * 1024 * 1024 + 16)
    res = _post_assess(big)
    assert res.status_code == 413, res.text


def test_tts_ok_and_speed():
    """TTS → 200 audio/wav, speed=slow는 SLOW_RATE로 전달 (설계 §4.1)."""
    tmp = Path(tempfile.gettempdir()) / "test_speech_api_tts.wav"
    tmp.write_bytes(_wav_bytes(seconds=0.1))
    with patch("app.speech.router.synthesize_to_wav", return_value=tmp) as m:
        res = client.get(TTS_URL, params={"text": "우리팀은 4팀이야"})
        assert res.status_code == 200, res.text
        assert res.headers["content-type"].startswith("audio/wav")
        assert m.call_args.kwargs["rate"] is None

        res = client.get(TTS_URL, params={"text": "우리팀은 4팀이야", "speed": "slow"})
        assert res.status_code == 200, res.text
        assert m.call_args.kwargs["rate"] == SLOW_RATE
    tmp.unlink(missing_ok=True)


def test_tts_text_limits_422():
    """text 상한 초과·빈 문자열 → 422 (남용 방지, 설계 §4.1)."""
    assert client.get(TTS_URL, params={"text": "가" * (TTS_TEXT_MAX_LENGTH + 1)}).status_code == 422
    assert client.get(TTS_URL, params={"text": ""}).status_code == 422
    assert client.get(TTS_URL, params={"text": "가", "speed": "빨리"}).status_code == 422


def test_openapi_schema():
    """새 엔드포인트가 OpenAPI 계약에 노출됨 (/docs가 프론트 계약서 역할)."""
    spec = client.get("/openapi.json").json()
    assert ASSESS_URL in spec["paths"]
    assert TTS_URL in spec["paths"]
    schemas = spec["components"]["schemas"]
    assert set(schemas["Reaction"]["properties"]) == REACTION_FIELDS
