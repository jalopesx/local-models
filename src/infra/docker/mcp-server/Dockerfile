# Build from the parent folder (src/infra/docker). The application sources live outside this
# build context, so they are passed as the named build context "mcp-src":
#   cd src/infra/docker
#   docker build -t mcp-server:1.0 --build-context mcp-src=../../python/mcp-server -f mcp-server/Dockerfile .
# (A COPY with "../" cannot leave the build context: Docker clamps it to the context root.)
FROM python:3.10-slim
WORKDIR /app
COPY --from=mcp-src requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=mcp-src mcp_server.py .
# The code folder is mounted here (Kubernetes hostPath / docker-compose volume).
ENV CODE_FOLDER=/app/code_folder \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=5000 \
    PYTHONUNBUFFERED=1
EXPOSE 5000
CMD ["python", "mcp_server.py"]
