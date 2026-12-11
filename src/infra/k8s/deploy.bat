@echo off
rem Applies the raw manifests (kustomize) of vector-db-server, mcp-server, embedding-server and llm-server in the local-models namespace.
rem Paths are relative to this script's folder, so it works from any current directory.
rem First: src\bin\create-vector-db-secrets.ps1 (database passwords), src\bin\preload-models.ps1 (images and model files)
rem and src\infra\docker\deploy.bat (mcp-server image)
rem Do not mix with the Helm charts: both create the same objects.
rem The namespace has its own folder: "kubectl delete -k" on a service never deletes the namespace (and its data).
cd /d "%~dp0"
kubectl apply -k .\namespace || exit /b 1
kubectl apply -k .\vector-db-server || exit /b 1
kubectl apply -k .\mcp-server || exit /b 1
kubectl apply -k .\embedding-server || exit /b 1
kubectl apply -k .\llm-server || exit /b 1
kubectl -n local-models get pods,svc
