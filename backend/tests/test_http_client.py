import pytest

from app.core.http import close_http_client, get_http_client


@pytest.mark.asyncio
async def test_shared_client_is_reused():
    try:
        first = get_http_client()
        assert get_http_client() is first
    finally:
        await close_http_client()


@pytest.mark.asyncio
async def test_client_is_recreated_after_close():
    first = get_http_client()
    await close_http_client()
    try:
        second = get_http_client()
        assert second is not first
        assert not second.is_closed
    finally:
        await close_http_client()


@pytest.mark.asyncio
async def test_close_is_idempotent():
    get_http_client()
    await close_http_client()
    await close_http_client()
