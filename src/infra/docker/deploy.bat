@echo off
rem Builds the mcp-server image into Docker Desktop's local image store, where the
rem Docker Desktop Kubernetes cluster picks it up (imagePullPolicy: IfNotPresent).
rem The sources (src\python\mcp-server) are outside this folder: they are passed as the
rem named build context "mcp-src" used by the Dockerfile's COPY --from=mcp-src.
cd /d "%~dp0"
docker build -t mcp-server:1.0 --build-context mcp-src=..\..\python\mcp-server -f mcp-server\Dockerfile .
