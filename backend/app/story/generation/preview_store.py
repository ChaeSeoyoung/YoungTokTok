"""최근 preview 인메모리 보관 — 장면 조회의 1차 소스 + Blob 미구성 개발 폴백.

설계: docs(공유) 2026-07-17-story-preview-to-speech-scenes-transfer.md §5.1
- 진실 원천은 Blob story.json이다. 이 스토어는 같은 프로세스에서 방금 만든
  preview의 Blob 왕복을 줄이는 캐시이자, storage 미구성 로컬 개발의 폴백일 뿐
  영속성을 보장하지 않는다 (멀티워커·재시작 시 miss → Blob 조회).
"""

from collections import OrderedDict
from uuid import UUID

from app.story.generation.schemas import StoryPreviewResponse

_MAX_ENTRIES = 50
_store: OrderedDict[UUID, StoryPreviewResponse] = OrderedDict()


def remember(preview: StoryPreviewResponse) -> None:
    _store[preview.story_id] = preview
    _store.move_to_end(preview.story_id)
    while len(_store) > _MAX_ENTRIES:
        _store.popitem(last=False)


def recall(story_id: UUID) -> StoryPreviewResponse | None:
    return _store.get(story_id)
