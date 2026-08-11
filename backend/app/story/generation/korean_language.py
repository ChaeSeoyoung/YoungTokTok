import re


PAIR_MAP = {
    "은/는": ("은", "는"),
    "이/가": ("이", "가"),
    "을/를": ("을", "를"),
    "과/와": ("과", "와"),
    "으로/로": ("으로", "로"),
    "이나/나": ("이나", "나"),
    "이랑/랑": ("이랑", "랑"),
    "이라는/라는": ("이라는", "라는"),
    "이라고/라고": ("이라고", "라고"),
    "아/야": ("아", "야"),
}


def _batchim_index(word: str) -> int:
    last = next((char for char in reversed(word.strip()) if char.isalnum()), "")
    if not "가" <= last <= "힣":
        return 0
    return (ord(last) - ord("가")) % 28


def _particle_for(word: str, pair: str) -> str:
    batchim, no_batchim = PAIR_MAP[pair]
    final_index = _batchim_index(word)
    if pair == "으로/로":
        return no_batchim if final_index in {0, 8} else batchim
    return batchim if final_index else no_batchim


def with_josa(word: str, pair: str) -> str:
    return f"{word}{_particle_for(word, pair)}"


def normalize_target_josa(text: str, target_word: str) -> str:
    result = text
    escaped = re.escape(target_word)
    for pair, (batchim, no_batchim) in PAIR_MAP.items():
        desired = _particle_for(target_word, pair)
        wrong = no_batchim if desired == batchim else batchim
        result = re.sub(
            rf"{escaped}{wrong}(?=\s|[.,!?\"'…:;]|$)",
            f"{target_word}{desired}",
            result,
        )
    return result


def normalize_known_josa(text: str, words: list[str] | tuple[str, ...]) -> str:
    result = text
    known_words = {word.strip() for word in words if word.strip()}
    for word in sorted(known_words, key=len, reverse=True):
        result = normalize_target_josa(result, word)
    return result
