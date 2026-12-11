@echo off
rem Builds the mcp-server and auth-server images into Docker Desktop's local image store, where
rem the Docker Desktop Kubernetes cluster picks them up (imagePullPolicy: IfNotPresent).
rem Their sources are outside this folder, so they are passed as named build contexts:
rem   mcp-server:  "mcp-src" (src\python\mcp-server)
rem   auth-server: "auth-config" (config\auth-server: realm and login theme) and "logos" (docs\logos)
cd /d "%~dp0"
docker build -t mcp-server:2.0 --build-context mcp-src=..\..\python\mcp-server -f mcp-server\Dockerfile . || exit /b 1
docker build -t auth-server:1.0 --build-context auth-config=..\..\..\config\auth-server --build-context logos=..\..\..\docs\logos -f auth-server\Dockerfile . || exit /b 1
