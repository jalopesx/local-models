@echo off
rem Builds the mcp-server image into Docker Desktop's local image store, where the
rem Docker Desktop Kubernetes cluster picks it up (imagePullPolicy: IfNotPresent).
cd /d "%~dp0"
docker build -t mcp-server:1.0 -f .\src\infra\docker\mcp-server\Dockerfile .
