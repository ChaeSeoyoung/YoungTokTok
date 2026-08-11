from app.speech.constants import SLOW_RATE


def test_learning_cue_uses_moderately_slow_rate() -> None:
    assert SLOW_RATE == "-15%"
