@echo off
rem Installs/upgrades the vector-db-server, auth-server, mcp-server, embedding-server, llm-server and web-server Helm charts in the local-models namespace.
rem Paths are relative to this script's folder, so it works from any current directory.
rem First: src\bin\create-vector-db-secrets.ps1 and src\bin\create-auth-server-secrets.ps1 (passwords), src\bin\preload-models.ps1 (images and model files)
rem and src\infra\docker\deploy.bat (mcp-server, auth-server and web-server images; mvn verify first)
cd /d "%~dp0"
helm upgrade --install vector-db-server .\vector-db-server -n local-models --create-namespace || exit /b 1
helm upgrade --install auth-server .\auth-server -n local-models || exit /b 1
helm upgrade --install mcp-server .\mcp-server -n local-models || exit /b 1
helm upgrade --install embedding-server .\embedding-server -n local-models || exit /b 1
helm upgrade --install llm-server .\llm-server -n local-models || exit /b 1
helm upgrade --install web-server .\web-server -n local-models || exit /b 1
kubectl -n local-models get pods,svc
