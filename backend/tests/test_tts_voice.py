from pathlib import Path
from unittest.mock import Mock, patch

import pytest

import azure.cognitiveservices.speech as speechsdk

from app.speech import tts
from app.core.config import get_speech_credentials


def test_speech_credentials_prefer_dedicated_speech_resource(monkeypatch):
    monkeypatch.setenv("FOUNDRY_KEY", "legacy-ai-key")
    monkeypatch.setenv("REGION", "koreacentral")
    monkeypatch.setenv("SPEECH_API_KEY", "dedicated-speech-key")
    monkeypatch.setenv("SPEECH_REGION", "eastus")

    assert get_speech_credentials() == ("dedicated-speech-key", "eastus")


def test_tts_uses_speech_voice_name_from_environment_by_default(
    monkeypatch, tmp_path
):
    voice_name = "ko-KR-Haena:MAI-Voice-2"
    monkeypatch.setenv("SPEECH_VOICE_NAME", voice_name)
    result = Mock(
        reason=speechsdk.ResultReason.SynthesizingAudioCompleted,
        audio_data=b"RIFF-haena-audio",
    )
    synthesizer = Mock()
    synthesizer.speak_text_async.return_value.get.return_value = result

    with (
        patch.object(tts, "_build_tts_config", return_value=Mock()) as build_config,
        patch.object(tts.speechsdk, "SpeechSynthesizer", return_value=synthesizer),
    ):
        output = tts.synthesize_to_wav(
            "안녕하세요", out_path=tmp_path / "voice.wav"
        )

    build_config.assert_called_once_with(voice_name, tts.PLAYBACK_FORMAT)
    assert output.read_bytes() == b"RIFF-haena-audio"


def test_tts_failure_is_not_masked_when_windows_keeps_temp_file_locked(tmp_path):
    result = Mock(
        reason=speechsdk.ResultReason.Canceled,
        cancellation_details=Mock(reason="error", error_details="voice unavailable"),
    )
    synthesizer = Mock()
    synthesizer.speak_text_async.return_value.get.return_value = result

    with (
        patch.object(tts, "_build_tts_config", return_value=Mock()),
        patch.object(tts.speechsdk, "SpeechSynthesizer", return_value=synthesizer),
        patch.object(Path, "unlink", side_effect=PermissionError("locked")),
        pytest.raises(tts.TtsError, match="voice unavailable"),
    ):
        tts.synthesize_to_wav(
            "안녕하세요",
            voice="ko-KR-Haena:MAI-Voice-2",
            out_path=tmp_path / "voice.wav",
        )
