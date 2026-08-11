"""프로세스 공유 DefaultAzureCredential 관리.

호출마다 자격증명을 새로 만들면 환경 탐색(IMDS/CLI 프로브)이 반복되고
내부 토큰 캐시도 버려진다. Azure SDK 가이드라인대로 인스턴스 하나를
프로세스 수명 동안 재사용한다 (스레드 안전, 종료 시 OS가 정리).
"""

from azure.identity import DefaultAzureCredential

_credential: DefaultAzureCredential | None = None


def get_azure_credential() -> DefaultAzureCredential:
    global _credential
    if _credential is None:
        _credential = DefaultAzureCredential(
            exclude_interactive_browser_credential=True
        )
    return _credential
