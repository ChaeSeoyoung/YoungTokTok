from collections.abc import Awaitable, Callable
from typing import Any

from app.core.config import AzureSettings
from app.core.http import get_http_client


PostFunction = Callable[..., Awaitable[dict[str, Any]]]
CATEGORY_BLOCK_THRESHOLDS = {
    "Hate": 2,
    "SelfHarm": 2,
    "Sexual": 4,
    "Violence": 2,
}


class AzureContentSafetyViolation(ValueError):
    pass


class AzureContentSafetyUnavailable(RuntimeError):
    pass


class AzureContentSafetyClient:
    def __init__(self, settings: AzureSettings, *, post: PostFunction | None = None) -> None:
        self.settings = settings
        self._post = post or self._default_post

    async def ensure_safe(self, text: str) -> None:
        endpoint = (self.settings.content_safety_endpoint or "").rstrip("/")
        api_key = self.settings.content_safety_api_key
        if not endpoint or not api_key:
            raise AzureContentSafetyUnavailable("content safety is not configured")

        body: dict[str, Any] = {
            "text": text,
            "categories": ["Hate", "SelfHarm", "Sexual", "Violence"],
            "haltOnBlocklistHit": True,
            "outputType": "FourSeverityLevels",
        }
        if self.settings.content_safety_blocklist:
            body["blocklistNames"] = [self.settings.content_safety_blocklist]

        try:
            response = await self._post(
                url=f"{endpoint}/contentsafety/text:analyze?api-version={self.settings.content_safety_api_version}",
                headers={"Ocp-Apim-Subscription-Key": api_key, "Content-Type": "application/json"},
                json_body=body,
                timeout=15.0,
            )
        except AzureContentSafetyViolation:
            raise
        except Exception as error:
            raise AzureContentSafetyUnavailable("content safety request failed") from error

        blocklist_matches = response.get("blocklistsMatch")
        category_analyses = response.get("categoriesAnalysis")
        if not isinstance(blocklist_matches, list) or not isinstance(category_analyses, list):
            raise AzureContentSafetyUnavailable("content safety returned invalid data")
        if blocklist_matches:
            raise AzureContentSafetyViolation("blocklist_match")
        try:
            unsafe = any(
                int(item["severity"]) >= CATEGORY_BLOCK_THRESHOLDS[item["category"]]
                for item in category_analyses
            )
        except (KeyError, TypeError, ValueError) as error:
            raise AzureContentSafetyUnavailable("content safety returned invalid data") from error
        if unsafe:
            raise AzureContentSafetyViolation("unsafe_category")

    @staticmethod
    async def _default_post(*, url: str, headers: dict[str, str], json_body: dict[str, Any], timeout: float) -> dict[str, Any]:
        response = await get_http_client().post(url, headers=headers, json=json_body, timeout=timeout)
        response.raise_for_status()
        return response.json()
