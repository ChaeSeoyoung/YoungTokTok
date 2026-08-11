from app.story.generation.korean_language import (
    normalize_known_josa,
    with_josa,
)


def test_particles_follow_final_consonant():
    assert with_josa("혈흔", "을/를") == "혈흔을"
    assert with_josa("사과", "을/를") == "사과를"
    assert with_josa("서윤", "과/와") == "서윤과"
    assert with_josa("민준", "은/는") == "민준은"


def test_direction_particle_honors_rieul_exception():
    assert with_josa("집", "으로/로") == "집으로"
    assert with_josa("길", "으로/로") == "길로"


def test_known_profile_words_are_normalized_without_touching_other_text():
    text = "민준는 애교을 무대과 함께 자연스럽게 표현했어요."

    assert normalize_known_josa(text, ["민준", "애교", "무대"]) == (
        "민준은 애교를 무대와 함께 자연스럽게 표현했어요."
    )
