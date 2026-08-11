"""ko-KR TTS 합성 모듈 — 참조 문장 듣기 API(router.py의 GET /tts)가 사용.

설계: docs/achieve/2026-07-16-tts-reference-playback.md
- 시크릿은 루트 .env(FOUNDRY_KEY/REGION)에서만 로드 (팀 확정, 커밋 금지).
- TTS용 SpeechConfig는 호출마다 생성 — 평가용 config에 voice/포맷이 섞이지 않고(§3.1),
  공유 config를 요청마다 변이하면 스레드풀(def 라우트) 동시 요청 간 경쟁이 되는 것을
  차단한다. 생성은 로컬 객체라 싸고, 자격 증명 조회는 core.config가 캐시한다.
  SpeechSynthesizer도 호출마다 생성.
- 캐시: %TEMP%/tts_cache_ko/<sha1>.wav — 같은 (voice|rate|format|text)는
  Azure 재호출 없이 기존 파일 반환 (§3.2).
- SSML prosody rate는 로케일 제한 없음(ko-KR 사용 가능) — Microsoft Learn
  speech-synthesis-markup-voice. 허용 범위 0.5~2배.
"""

import hashlib
import os
import tempfile
import threading
from contextlib import suppress
from pathlib import Path
from xml.sax.saxutils import escape

import azure.cognitiveservices.speech as speechsdk

from app.core.config import ConfigError, get_speech_credentials, get_speech_voice_name
from app.speech.constants import LOCALE

TTS_VOICE = "ko-KR-SunHiNeural"
# 재생용은 평가 입력(16kHz) 제약이 없으므로 음질이 나은 24kHz 사용 (§3.4)
PLAYBACK_FORMAT = speechsdk.SpeechSynthesisOutputFormat.Riff24Khz16BitMonoPcm
CACHE_DIR = Path(tempfile.gettempdir()) / "tts_cache_ko"

class TtsError(Exception):
    """TTS 합성 실패 — 사용자 보고용."""


def _build_tts_config(
    voice: str, output_format: speechsdk.SpeechSynthesisOutputFormat
) -> speechsdk.SpeechConfig:
    """요청별 새 config — voice/포맷을 생성 시점에 고정해 공유 상태 변이를 없앤다."""
    try:
        key, region = get_speech_credentials()
    except ConfigError as e:
        raise TtsError(str(e)) from e
    config = speechsdk.SpeechConfig(subscription=key, region=region)
    config.speech_synthesis_voice_name = voice
    config.set_speech_synthesis_output_format(output_format)
    return config


def _build_ssml(text: str, voice: str, rate: str) -> str:
    # rate는 서버 측 고정값만 넣는다. text는 자동화 시 외부 데이터가 들어올 수
    # 있으므로 항상 이스케이프 (§3.5)
    return (
        f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{LOCALE}">'
        f'<voice name="{voice}"><prosody rate="{rate}">{escape(text)}</prosody></voice>'
        f"</speak>"
    )


def synthesize_to_wav(
    text: str,
    *,
    rate: str | None = None,
    voice: str | None = None,
    output_format: speechsdk.SpeechSynthesisOutputFormat = PLAYBACK_FORMAT,
    out_path: Path | None = None,
) -> Path:
    """텍스트를 WAV로 합성하고 파일 경로를 반환.

    rate: None이면 원속도(speak_text), "-15%" 등이면 SSML prosody로 조절.
    out_path: None이면 캐시 디렉터리 사용(동일 입력은 Azure 재호출 없음),
              지정하면 캐시 없이 항상 새로 합성한다 (스모크 테스트처럼
              매 실행이 인증 검증을 겸하는 경우).
    """
    voice = voice or get_speech_voice_name()
    if out_path is None:
        key = hashlib.sha1(
            f"{voice}|{rate}|{output_format.name}|{text}".encode()
        ).hexdigest()
        wav_path = CACHE_DIR / f"{key}.wav"
        if wav_path.exists():
            return wav_path
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        # 같은 키의 동시 요청이 같은 캐시 경로에 합성하면 파일이 깨진다 — 요청별
        # 임시 경로에 합성 후 os.replace로 원자 교체 (제거 설계 §4.1, Gradio 단일
        # 큐에서는 드러나지 않던 경쟁)
        write_path = CACHE_DIR / f"{key}.{os.getpid()}-{threading.get_ident()}.tmp"
    else:
        wav_path = write_path = Path(out_path)

    synthesizer = speechsdk.SpeechSynthesizer(
        speech_config=_build_tts_config(voice, output_format),
        # SDK가 Windows 출력 파일 핸들을 늦게 해제해 rename/unlink를 막는 문제가
        # 있으므로 메모리로 합성한 뒤 애플리케이션이 파일을 기록한다.
        audio_config=None,
    )
    if rate is None:
        result = synthesizer.speak_text_async(text).get()
    else:
        result = synthesizer.speak_ssml_async(_build_ssml(text, voice, rate)).get()

    if result.reason != speechsdk.ResultReason.SynthesizingAudioCompleted:
        # 합성 결과의 취소 상세는 result.cancellation_details가 올바른 API
        # (CancellationDetails(result)는 인식 결과 전용 — SDK speech.py 확인)
        details = result.cancellation_details
        # Windows에서는 Speech SDK가 실패 직후에도 파일 핸들을 잠시 잡을 수 있다.
        # 정리 오류가 실제 Azure 취소 원인을 가리지 않도록 best-effort로 삭제한다.
        with suppress(OSError):
            write_path.unlink(missing_ok=True)
        if details is not None:
            raise TtsError(f"TTS 합성 실패: {details.reason} / {details.error_details}")
        raise TtsError(f"TTS 합성 실패: {result.reason}")
    write_path.write_bytes(bytes(result.audio_data))
    if write_path != wav_path:
        os.replace(write_path, wav_path)  # 완성본만 캐시 경로에 노출 (경쟁 시 마지막 승자)
    return wav_path
