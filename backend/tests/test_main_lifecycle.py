"""앱 생애주기 테스트 — lifespan 종료 정리 계약 (pytest 도입 설계 §3.5.2).

모듈 전역 TestClient는 lifespan을 실행하지 않으므로, 이 파일만 컨텍스트 매니저로
진입해 main._lifespan의 종료 정리(close_http_client)를 검증한다 (Starlette 공식:
블록 진입 시 lifespan 실행, 종료 시 teardown 실행).
내부화(통합 설계 §8-3) 이후 공유 클라이언트는 app.core.http 하나뿐이다.
실행: .venv\\Scripts\\python.exe -m pytest tests\\test_main_lifecycle.py
"""

import httpx2
from fastapi.testclient import TestClient

from app.core import http as core_http
from app.main import app


def test_lifespan_shutdown_closes_shared_client():
    """앱 종료 시 공유 AsyncClient가 정리된다 — 커넥션 누수 방지 계약."""
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        # 공유 클라이언트를 생성시켜 정리 대상이 존재하는 상태를 만든다
        created = core_http.get_http_client()
        assert isinstance(created, httpx2.AsyncClient)
        assert not created.is_closed
    assert created.is_closed  # lifespan teardown이 aclose() 수행
    assert core_http._client is None  # 재기동 시 재생성되도록 원복
