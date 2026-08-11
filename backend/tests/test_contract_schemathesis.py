"""OpenAPI 계약 fuzz — 외부 의존 없는 공개 경로 (pytest 도입 설계 §3.5.4).

schemathesis가 /openapi.json에서 케이스를 생성해 응답이 계약(문서화된 상태 코드·
스키마)을 지키는지 검증한다. 라우트의 responses= 선언이 빠지면 여기서
UndefinedStatusCode로 검출된다(실측 8에서 404 미문서화를 실제로 잡아낸 방식).

대상: /health + deprecated seed 장면 API(/api/scenes 계열) — 원천(스토리 백엔드)·
Azure 호출이 없는 경로만. story v1·speech 경로는 mock 결합 설계 후 확장(설계 §3.5.4).
실행: .venv\\Scripts\\python.exe -m pytest tests\\test_contract_schemathesis.py
"""

import schemathesis

from app.main import app

schema = schemathesis.openapi.from_asgi("/openapi.json", app)


@schema.include(path_regex=r"^/(health|api/scenes)").parametrize()
def test_public_contract(case):
    case.call_and_validate()
