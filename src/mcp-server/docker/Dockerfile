# mcp-server: MCP tools for the LLM and the knowledge-base administration API (Python, MCP SDK 2.x),
# with Tesseract OCR (Portuguese and English) for scanned PDF pages.
# Build context: src/mcp-server (only the application and its configuration are sent: Dockerfile.dockerignore).
# Normally built by src/mcp-server/build-mcp-server.ps1 (mvn -Pimage):
#   docker build -t mcp-server:<version> -f src/mcp-server/docker/Dockerfile src/mcp-server
# Image version: pom.xml (mcp-server.image.tag).
FROM python:3.12-slim-trixie
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-por tesseract-ocr-eng \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY python/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY config/config.yaml /app/config.yaml
COPY python/mcp_server /app/mcp_server
RUN find /app -name __pycache__ -prune -exec rm -rf {} + \
 && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin mcp
# The code folder is mounted here (Kubernetes hostPath). Configuration: MCP_CONFIG (a ConfigMap in
# Kubernetes); database password: KNOWLEDGE_DB_PASSWORD (a Secret).
ENV MCP_CONFIG=/app/config.yaml \
    OMP_THREAD_LIMIT=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
USER 10001
EXPOSE 5000
CMD ["python", "-m", "mcp_server"]
