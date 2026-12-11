@echo off
rem Installs/upgrades the mcp-server and llm-server Helm charts in the local-models namespace.
rem Paths are relative to this script's folder, so it works from any current directory.
rem Build the mcp-server image first: src\infra\docker\deploy.bat
cd /d "%~dp0"
helm upgrade --install mcp-server .\mcp-server -n local-models --create-namespace || exit /b 1
helm upgrade --install llm-server .\llm-server -n local-models || exit /b 1
kubectl -n local-models get pods,svc
