import json
from uuid import UUID

import pytest

from app.core.config import AzureSettings
from app.story.generation.blob_service import BlobArtifactStore


STORY_ID = UUID("12345678-1234-5678-1234-567812345678")


class FakeDownload:
    def __init__(self, data):
        self.data = data

    def readall(self):
        return self.data


class FakeBlobClient:
    def __init__(self, data):
        self.data = data

    def download_blob(self):
        return FakeDownload(self.data)


class FakeContainer:
    def __init__(self):
        self.uploads = []
        self.downloads = {}

    def upload_blob(self, *, name, data, overwrite, content_settings):
        self.uploads.append({"name": name, "data": data, "overwrite": overwrite, "content_type": content_settings.content_type})

    def get_blob_client(self, blob_name):
        return FakeBlobClient(self.downloads[blob_name])


def settings():
    return AzureSettings(
        storage_account_url="https://storage.blob.core.windows.net",
        storage_container="learning-content",
    )


def test_storage_configuration_accepts_url_or_connection_string():
    assert not AzureSettings().storage_enabled
    assert settings().storage_enabled
    assert AzureSettings(storage_connection_string="UseDevelopmentStorage=true").storage_enabled


@pytest.mark.asyncio
async def test_save_artifacts_uses_five_uuid_scene_paths_and_content_types():
    container = FakeContainer()
    store = BlobArtifactStore(settings(), container=container)
    story = {"story_id": str(STORY_ID), "source": "azure_openai"}

    await store.save_artifacts(
        STORY_ID,
        story,
        {number: f"png-{number}".encode() for number in range(1, 6)},
    )

    assert [item["name"] for item in container.uploads] == [
        f"stories/{STORY_ID}/story.json",
        *[f"stories/{STORY_ID}/scenes/scene-{number:02d}.png" for number in range(1, 6)],
    ]
    assert json.loads(container.uploads[0]["data"].decode("utf-8")) == story
    assert container.uploads[0]["content_type"] == "application/json; charset=utf-8"
    assert all(item["content_type"] == "image/png" for item in container.uploads[1:])


@pytest.mark.asyncio
async def test_save_artifacts_can_store_json_without_images():
    container = FakeContainer()
    store = BlobArtifactStore(settings(), container=container)

    await store.save_artifacts(STORY_ID, {"story_id": str(STORY_ID)}, {})

    assert [item["name"] for item in container.uploads] == [f"stories/{STORY_ID}/story.json"]


@pytest.mark.asyncio
async def test_download_image_uses_requested_private_scene_path():
    container = FakeContainer()
    path = f"stories/{STORY_ID}/scenes/scene-04.png"
    container.downloads[path] = b"private-png"
    store = BlobArtifactStore(settings(), container=container)

    result = await store.download_image(STORY_ID, 4)

    assert result == b"private-png"
