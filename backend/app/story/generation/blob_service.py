import asyncio
import json
from typing import Any
from uuid import UUID

from azure.storage.blob import BlobServiceClient, ContentSettings

from app.core.credentials import get_azure_credential
from app.core.config import AzureSettings


class BlobArtifactStore:
    def __init__(self, settings: AzureSettings, *, container=None) -> None:
        self.settings = settings
        self._container = container or self._build_container()

    async def save_artifacts(
        self,
        story_id: UUID,
        story_data: dict[str, Any],
        images: dict[int, bytes],
    ) -> None:
        story_bytes = json.dumps(
            story_data,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        await asyncio.to_thread(
            self._container.upload_blob,
            name=self.story_path(story_id),
            data=story_bytes,
            overwrite=True,
            content_settings=ContentSettings(content_type="application/json; charset=utf-8"),
        )
        for scene_no, image_bytes in sorted(images.items()):
            await asyncio.to_thread(
                self._container.upload_blob,
                name=self.image_path(story_id, scene_no),
                data=image_bytes,
                overwrite=True,
                content_settings=ContentSettings(content_type="image/png"),
            )

    async def download_story(self, story_id: UUID) -> dict[str, Any]:
        blob_client = self._container.get_blob_client(self.story_path(story_id))
        downloader = await asyncio.to_thread(blob_client.download_blob)
        raw = await asyncio.to_thread(downloader.readall)
        return json.loads(raw)

    async def download_image(self, story_id: UUID, scene_no: int = 1) -> bytes:
        blob_client = self._container.get_blob_client(self.image_path(story_id, scene_no))
        downloader = await asyncio.to_thread(blob_client.download_blob)
        return await asyncio.to_thread(downloader.readall)

    @staticmethod
    def story_path(story_id: UUID) -> str:
        return f"stories/{story_id}/story.json"

    @staticmethod
    def image_path(story_id: UUID, scene_no: int = 1) -> str:
        if not 1 <= scene_no <= 5:
            raise ValueError("scene number must be between 1 and 5")
        return f"stories/{story_id}/scenes/scene-{scene_no:02d}.png"

    def _build_container(self):
        if not self.settings.storage_enabled:
            raise ValueError("Blob storage is not configured")
        if self.settings.storage_connection_string:
            service = BlobServiceClient.from_connection_string(
                self.settings.storage_connection_string
            )
        else:
            service = BlobServiceClient(
                account_url=self.settings.storage_account_url,
                credential=get_azure_credential(),
            )
        return service.get_container_client(self.settings.storage_container)
