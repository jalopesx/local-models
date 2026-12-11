@echo off
rem Applies the raw manifests (kustomize) of mcp-server and llm-server in the local-models namespace.
rem Paths are relative to this script's folder, so it works from any current directory.
rem Build the mcp-server image first: src\infra\docker\deploy.bat
rem Do not mix with the Helm charts: both create the same objects.
cd /d "%~dp0"
kubectl apply -k .\mcp-server || exit /b 1
kubectl apply -k .\llm-server || exit /b 1
kubectl -n local-models get pods,svc
