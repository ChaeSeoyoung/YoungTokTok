"""업로드 오디오 디코딩·전처리 — speech REST API(router.py)가 사용.

설계: docs/achieve/2026-07-18-gradio-dependency-removal.md §2.3·§4.1 (개정 ⑤ 반영)
- WAV 파싱은 float로 읽고 **직접 int16 스케일로 변환**한다. 이유(구현 중 실측):
  dtype="int16" 읽기는 FLOAT subtype WAV에서 스케일 없이 캐스팅되어 전부 0이 된다
  (libsndfile의 float 파일→정수 읽기 스케일은 SFC_SET_SCALE_FLOAT_INT_READ 옵트인
  커맨드 — soundfile은 켜지 않음). 반면 float 읽기는 PCM_16/24bit/FLOAT 모든
  subtype에서 [-1, 1] 정규화를 보장하므로, ×32768 스케일 한 번으로 int16 전제인
  기존 전처리·SILENCE_PEAK를 그대로 쓸 수 있다.
- 계약은 WAV(PCM)뿐 — libsndfile이 우연히 디코딩하는 포맷(flac·ogg 등)은
  비보장 영역 (설계 §3.2).
"""

import io

import numpy as np
import soundfile as sf
import soxr

TARGET_SR = 16_000  # Azure 기본 입력 포맷: WAV 16kHz/16bit/mono PCM
SILENCE_PEAK = 500  # int16 최대 32767 — 이 수준이면 사실상 무음 (CLI 실측으로 검증된 임계값)


class AudioDecodeError(Exception):
    """지원하지 않는 오디오 포맷 — API는 415로 매핑."""


def decode_audio_int16(payload: bytes) -> tuple[int, np.ndarray]:
    """업로드 바이트 → (sample_rate, int16 스케일 ndarray). 디코딩 실패 시 AudioDecodeError."""
    try:
        data, sr = sf.read(io.BytesIO(payload), dtype="float64")  # 모든 subtype에서 [-1,1]
    except (sf.LibsndfileError, RuntimeError) as e:
        raise AudioDecodeError(
            "오디오를 해석할 수 없습니다 — WAV(PCM) 형식으로 보내주세요. "
            "(MediaRecorder의 webm/mp4는 지원하지 않음)"
        ) from e
    data = np.clip(np.round(data * 32768.0), -32768, 32767).astype(np.int16)
    return sr, data


def to_mono_16k_int16(sr: int, data: np.ndarray) -> np.ndarray:
    """브라우저 오디오(임의 샘플레이트, mono/stereo) → 16kHz/mono/int16 (구 ui.py에서 이동)."""
    if data.ndim == 2:  # (samples, channels) → 채널 평균으로 mono화
        data = data.mean(axis=1)
    if data.dtype != np.int16:  # mean 결과(float64) 등을 int16으로 복원
        data = np.clip(np.round(data), -32768, 32767).astype(np.int16)
    if sr != TARGET_SR:
        data = soxr.resample(data, sr, TARGET_SR)
    return data


def is_silence(data: np.ndarray) -> bool:
    """무음 판정 — int16 스케일 전제 (SILENCE_PEAK 주석 참고).

    np.abs를 int16에 직접 쓰면 -32768에서 오버플로(-32768 유지)해 풀스케일
    음성이 무음 판정된다 — min/max를 Python int로 올려 비교 (2026-07-19 실측).
    """
    if not data.size:
        return True
    peak = max(int(data.max()), -int(data.min()))
    return peak < SILENCE_PEAK
