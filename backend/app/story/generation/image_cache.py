"""Small process-local cache for freshly generated scene images.

This keeps local demos working when Azure Blob is unavailable or the current
credential is read-only. Blob remains the durable source when configured.
"""

from collections import OrderedDict
from uuid import UUID


_MAX_STORIES = 50
_store: OrderedDict[UUID, dict[int, bytes]] = OrderedDict()


def remember(story_id: UUID, images: dict[int, bytes]) -> None:
    if not images:
        return
    _store[story_id] = dict(images)
    _store.move_to_end(story_id)
    while len(_store) > _MAX_STORIES:
        _store.popitem(last=False)


def recall(story_id: UUID, scene_no: int) -> bytes | None:
    images = _store.get(story_id)
    return images.get(scene_no) if images is not None else None
