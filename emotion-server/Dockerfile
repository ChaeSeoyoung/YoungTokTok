# 감정 GNN v2 추론 서버 — Azure App Service(커스텀 컨테이너, Linux) 배포용.
# emotion-server 폴더에서 빌드한다:
#   docker build -t youngtoktok-emotion .
# 설계: docs/design/2026-07-22-azure-deployment.md §6

FROM python:3.10-slim-bookworm

# MediaPipe/OpenCV 런타임 네이티브 라이브러리. slim 이미지엔 없어서 `import cv2/mediapipe` 시
# "libGL.so.1: cannot open shared object file" 로 죽는다(설계 §6.2 팩트체크).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    TF_CPP_MIN_LOG_LEVEL=2

WORKDIR /app

# 의존성 먼저 설치(레이어 캐시). 무거운 스택이라 코드 변경 시 재설치를 피한다.
COPY requirements-server.txt ./requirements-server.txt
# 컨테이너 내 단일 앱이라 시스템 파이썬에 설치(venv 불필요). root 실행 경고는 컨테이너에서 무해하므로 억제.
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements-server.txt

# 모델은 저장소에 포함하지 않는다. 빌드 전에 models/GNN_v2.keras를 준비해야 한다.
COPY main_v2.py /app/main_v2.py
COPY models/GNN_v2.keras /app/models/GNN_v2.keras

# 비루트 실행(보안). /app 소유권 이전 후 사용자 전환.
RUN useradd --create-home --uid 10001 appuser && chown -R appuser:appuser /app
USER appuser

WORKDIR /app
EXPOSE 8000

# gunicorn + uvicorn worker 1개: 모델을 1회만 로드해 메모리를 경계짓는다. 추론은 프로세스 내
# Lock으로 직렬화되므로(FaceMesh는 thread-safe 아님) 동시성 확장은 App Service 인스턴스
# 스케일아웃으로 처리한다(설계 §5.2). App Service는 WEBSITES_PORT=8000 로 이 포트를 매핑한다.
CMD ["gunicorn", "main_v2:app", \
     "-k", "uvicorn.workers.UvicornWorker", \
     "-w", "1", \
     "-b", "0.0.0.0:8000", \
     "--timeout", "120", \
     "--graceful-timeout", "30", \
     "--access-logfile", "-", \
     "--error-logfile", "-"]
