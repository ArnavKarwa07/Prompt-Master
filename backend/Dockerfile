# syntax=docker/dockerfile:1

# ---- Builder stage: install pinned Python dependencies into an isolated venv ----
FROM python:3.11-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ---- Runtime stage: minimal non-root image ----
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/code \
    PATH="/opt/venv/bin:$PATH" \
    PORT=8080

RUN groupadd --system appuser && \
    useradd --system --gid appuser --create-home --home-dir /home/appuser appuser

WORKDIR /code

COPY --from=builder /opt/venv /opt/venv
COPY --chown=appuser:appuser pyproject.toml requirements.txt ./
COPY --chown=appuser:appuser app ./app
COPY --chown=appuser:appuser promptmaster ./promptmaster
COPY --chown=appuser:appuser knowledge_base ./knowledge_base

USER appuser

EXPOSE 8080

# Healthcheck probes GET /health on the active PORT using Python stdlib (no curl required).
# Works in both FastAPI mode and Streamable HTTP MCP mode (where /health is unauthenticated;
# /mcp still requires MCP_AUTH_TOKEN for remote deployments).
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; port = os.environ.get('PORT', '8080'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=4).close()"]

# Default: FastAPI companion web server (respects platform PORT env var).
# Optional remote Streamable HTTP MCP mode (set MCP_AUTH_TOKEN and override CMD):
#   sh -c "exec python -m promptmaster.mcp_server --transport streamable-http --host 0.0.0.0 --port ${PORT:-8080} --path /mcp"
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers"]
