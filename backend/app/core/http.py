"""프로세스 공유 httpx2 AsyncClient 관리.

호출마다 AsyncClient를 새로 만들면 커넥션 풀과 TLS 핸드셰이크가 매번 버려진다.
지연 생성한 클라이언트 하나를 재사용하고, 앱 종료(lifespan)에서 정리한다.
타임아웃은 호출 성격이 달라(텍스트 30s, 이미지 90s) 요청 단위로 지정한다.
"""

import httpx2

_client: httpx2.AsyncClient | None = None


def get_http_client() -> httpx2.AsyncClient:
    # 동기 함수라 이벤트 루프 한 개 안에서는 원자적으로 실행된다 (생성 경합 없음)
    global _client
    if _client is None or _client.is_closed:
        _client = httpx2.AsyncClient()
    return _client


async def close_http_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
