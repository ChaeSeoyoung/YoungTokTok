"""TTL+LRU 인메모리 캐시 — 불변 장면 데이터의 pull-through 캐시 (전달 설계 §7.1).

- 데이터는 story_id 단위로 생성 후 불변이라 TTL은 정합성이 아닌 메모리 관리 수단.
- 워커별 캐시 중복은 무해(미스 시 원천 재조회) — 공유 캐시(Redis)는 §14 보류 결정.
- 외부 의존성 없이 표준 라이브러리로 구현 (story feature 자립 원칙).
"""

import time
from collections import OrderedDict
from typing import Any, Hashable


class TTLCache:
    def __init__(
        self, maxsize: int, ttl_seconds: float, *, clock=time.monotonic
    ) -> None:
        self._maxsize = maxsize
        self._ttl = ttl_seconds
        self._clock = clock
        self._entries: OrderedDict[Hashable, tuple[float, Any]] = OrderedDict()

    def get(self, key: Hashable) -> Any | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if self._clock() >= expires_at:
            del self._entries[key]
            return None
        self._entries.move_to_end(key)  # LRU 갱신
        return value

    def set(self, key: Hashable, value: Any) -> None:
        self._entries[key] = (self._clock() + self._ttl, value)
        self._entries.move_to_end(key)
        while len(self._entries) > self._maxsize:
            self._entries.popitem(last=False)

    def clear(self) -> None:
        self._entries.clear()
