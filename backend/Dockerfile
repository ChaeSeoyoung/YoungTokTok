# syntax=docker/dockerfile:1
# ASCII-only comments in this file (azure-cli cp949 packer pitfall - team rule).
# Design: branchs/docs/2026-07-21-integrated-backend-design.md section 7.1
# Merge base: story multistage Dockerfile + speech runtime apt deps + assets.

# ---------- 1) deps: isolated dependency install (layer cache reuse) ----------
FROM python:3.12-slim-bookworm AS deps
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1
COPY requirements.txt /tmp/requirements.txt
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade -r /tmp/requirements.txt

# ---------- 2) runtime: image pushed to ACR ----------
# Base stays bookworm: Speech SDK does not support Debian 13/trixie (measured).
FROM python:3.12-slim-bookworm AS runtime
WORKDIR /code
# Speech SDK Linux runtime requirements: OpenSSL + ALSA + CA certs
# (Microsoft Learn setup-platform). Missing these = SDK load failure at runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates libssl3 libasound2 \
    && rm -rf /var/lib/apt/lists/*
# Port is runtime-configurable via UVICORN_PORT (uvicorn reads UVICORN_* env).
# Keep host/port out of CMD so env stays authoritative.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    UVICORN_HOST=0.0.0.0 \
    UVICORN_PORT=8000
COPY --from=deps /opt/venv /opt/venv
COPY app ./app
COPY login_app ./login_app
COPY assets ./assets
# Non-root execution - reduce blast radius on container compromise
RUN useradd --create-home --uid 1000 appuser
USER appuser
EXPOSE 8000
# slim image has no curl - use stdlib for /health (shell form: UVICORN_PORT expansion).
# Local docker/compose only; ACA ignores this and uses YAML probes (design 7.1-6).
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c 'import os, sys, urllib.request; sys.exit(0 if urllib.request.urlopen("http://127.0.0.1:%s/health" % os.environ.get("UVICORN_PORT", "8000"), timeout=2).status == 200 else 1)'
# exec form required (graceful shutdown + lifespan). Single worker: replica
# count is managed by the orchestrator (Container Apps).
# --proxy-headers: restore client IP/scheme behind the ACA TLS-terminating ingress.
CMD ["uvicorn", "app.main:app", "--proxy-headers", "--forwarded-allow-ips", "*"]

# ---------- 3) dev: local development (tests included, compose runs --reload) ----------
FROM runtime AS dev
# dev tools (pytest etc.) live in requirements-dev.txt, not in the runtime image
# (they were mixed into runtime requirements in the story repo - fixed here).
# /opt/venv is root-owned, so switch user for the install only.
USER root
COPY requirements-dev.txt /tmp/requirements-dev.txt
RUN /opt/venv/bin/pip install --no-cache-dir -r /tmp/requirements-dev.txt
USER appuser
COPY pyproject.toml ./pyproject.toml
COPY tests ./tests
CMD ["uvicorn", "app.main:app", "--reload"]
