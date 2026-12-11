@echo off
rem Installs/upgrades the vector-db-server, mcp-server, embedding-server and llm-server Helm charts in the local-models namespace.
rem Paths are relative to this script's folder, so it works from any current directory.
rem First: src\bin\create-vector-db-secrets.ps1 (database passwords), src\bin\preload-models.ps1 (images and model files)
rem and src\infra\docker\deploy.bat (mcp-server image)
cd /d "%~dp0"
helm upgrade --install vector-db-server .\vector-db-server -n local-models --create-namespace || exit /b 1
helm upgrade --install mcp-server .\mcp-server -n local-models || exit /b 1
helm upgrade --install embedding-server .\embedding-server -n local-models || exit /b 1
helm upgrade --install llm-server .\llm-server -n local-models || exit /b 1
kubectl -n local-models get pods,svc
