"""ko-KR 발음 평가 핵심 로직 — speech REST API(router.py)가 사용.

설계: docs/achieve/2026-07-16-gradio-pronunciation-webui.md §3.2,
    docs/achieve/2026-07-16-feature-based-backend-structure.md §4.3
- .env 읽기는 core.config 단일 진입점 사용, SpeechConfig 생성은 Azure 의존이라 여기서.
- 라이브러리이므로 실패는 sys.exit이 아니라 PronunciationError로 던진다.
- SpeechConfig는 호출자가 재사용 가능, SpeechRecognizer는 요청마다 생성 (동시성 안전).

ko-KR 제약: 프로소디 평가·음절 그룹·음소 이름(IPA/SAPI)은 en-US 전용이라 사용하지 않음.
"""

import json
from pathlib import Path

import azure.cognitiveservices.speech as speechsdk

from app.core.config import ConfigError, get_speech_credentials
from app.speech.constants import DEFAULT_REFERENCE_TEXT, LOCALE


class PronunciationError(Exception):
    """설정 누락, 인식 실패 등 발음 평가 파이프라인의 사용자 보고용 오류."""


class NoSpeechError(PronunciationError):
    """말소리가 인식되지 않음(NoMatch 등) — 설정 오류와 달리 재시도 유도 대상.

    아동 UI는 이 경우 에러 박스 대신 리액션 카드로 안내한다
    (docs/achieve/2026-07-16-child-praise-reaction.md §4.2).
    """


def load_speech_config() -> speechsdk.SpeechConfig:
    try:
        key, region = get_speech_credentials()
    except ConfigError as e:
        raise PronunciationError(str(e)) from e
    return speechsdk.SpeechConfig(subscription=key, region=region)


def assess_wav(
    wav_path: Path,
    reference_text: str = DEFAULT_REFERENCE_TEXT,
    config: speechsdk.SpeechConfig | None = None,
) -> dict:
    """WAV 파일(16kHz/16bit/mono 권장)을 참조 텍스트와 비교해 발음 점수를 반환.

    반환 dict:
    recognized_text, accuracy, fluency, completeness, pron_score,
    words=[{word, accuracy_score, error_type}]
    """
    if config is None:
        config = load_speech_config()

    audio_config = speechsdk.audio.AudioConfig(filename=str(wav_path))
    recognizer = speechsdk.SpeechRecognizer(
        speech_config=config, language=LOCALE, audio_config=audio_config
    )
    pa_config = speechsdk.PronunciationAssessmentConfig(
        reference_text=reference_text,
        grading_system=speechsdk.PronunciationAssessmentGradingSystem.HundredMark,
        granularity=speechsdk.PronunciationAssessmentGranularity.Phoneme,
        enable_miscue=True,
    )
    pa_config.apply_to(recognizer)

    result = recognizer.recognize_once_async().get()
    if result is None:
        raise PronunciationError("음성 인식 결과가 없습니다")
    if result.reason == speechsdk.ResultReason.Canceled:
        details = speechsdk.CancellationDetails(result)
        raise PronunciationError(f"발음 평가 취소됨: {details.reason} / {details.error_details}")
    if result.reason != speechsdk.ResultReason.RecognizedSpeech:
        raise NoSpeechError(
            f"음성 인식 실패: {result.reason} (말소리가 인식되지 않았을 수 있음)"
        )

    pa_result = speechsdk.PronunciationAssessmentResult(result)
    raw = result.properties.get(speechsdk.PropertyId.SpeechServiceResponse_JsonResult)
    if not raw:  # 인식 성공인데 상세 JSON 부재 — TypeError 500 대신 502로 보고
        raise PronunciationError("평가 상세 응답(JsonResult)이 없습니다")
    words = json.loads(raw)["NBest"][0]["Words"]
    return {
        "recognized_text": result.text,
        "accuracy": pa_result.accuracy_score,
        "fluency": pa_result.fluency_score,
        "completeness": pa_result.completeness_score,
        "pron_score": pa_result.pronunciation_score,
        "words": [
            {
                "word": w["Word"],
                "accuracy_score": w.get("PronunciationAssessment", {}).get("AccuracyScore"),
                "error_type": w.get("PronunciationAssessment", {}).get("ErrorType"),
            }
            for w in words
        ],
    }
