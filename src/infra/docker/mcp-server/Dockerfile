# Build from the repository root:
#   docker build -t mcp-server:1.0 -f src/infra/docker/mcp-server/Dockerfile .
FROM python:3.10-slim
WORKDIR /app
COPY ./src/python/mcp-server/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ./src/python/mcp-server/mcp_server.py .
# The code folder is mounted here (Kubernetes hostPath / docker-compose volume).
ENV CODE_FOLDER=/app/code_folder \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=5000 \
    PYTHONUNBUFFERED=1
EXPOSE 5000
CMD ["python", "mcp_server.py"]
