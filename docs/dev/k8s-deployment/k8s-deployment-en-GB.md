# Kubernetes Deployment (Docker Desktop)

Two services in the `local-models` namespace of the Docker Desktop Kubernetes cluster, on one PC (RTX 5060):

| Service | Image | Kubernetes Service | Address |
|---|---|---|---|
| `llm-server` | `vllm/vllm-openai:latest` (Qwen/Qwen3-14B-AWQ) | `LoadBalancer` 8987 → 8000 | `http://localhost:8987/v1` (from the PC) |
| `mcp-server` | `mcp-server:1.0` (built locally) | `ClusterIP` 5000 | `http://mcp-server.local-models.svc.cluster.local:5000` (inside the cluster only) |

The `llm-server` pod gets the mcp-server address in the `MCP_SERVER_URL` environment variable.

Volumes (Docker Desktop exposes `C:` at `/run/desktop/mnt/host/c`):

- mcp-server: `C:\work\local-models\src` → `/app/code_folder` (`CODE_FOLDER`)
- llm-server: `%USERPROFILE%\.cache\huggingface` → `/root/.cache/huggingface` (model cache, survives restarts)

Files:

- Raw manifests: `src/infra/k8s/mcp-server/`, `src/infra/k8s/llm-server/` (with a `kustomization.yaml` each)
- Helm charts: `src/infra/helm/mcp-server/`, `src/infra/helm/llm-server/`
- Image build: `src/infra/docker/deploy.bat` (Dockerfile in `src/infra/docker/mcp-server/`, sources passed as the named build context `mcp-src`)

## Prerequisites

1. Docker Desktop → Settings → Kubernetes → *Enable Kubernetes* with the **kubeadm** provisioning method
   (the `/run/desktop/mnt/host/c` paths are for that mode; Docker Desktop's *kind* mode does not see them).
2. `kubectl config use-context docker-desktop`
3. GPU in Kubernetes: install the NVIDIA device plugin and check that the node lists `nvidia.com/gpu`:

   ```powershell
   kubectl apply -f https://raw.githubusercontent.com/NVIDIA/k8s-device-plugin/v0.17.0/deployments/static/nvidia-device-plugin.yml
   kubectl describe node docker-desktop | Select-String nvidia.com/gpu
   ```

   Without it the llm-server pod stays `Pending` (`Insufficient nvidia.com/gpu`).
4. Build the mcp-server image into Docker Desktop's image store (the cluster uses it with `imagePullPolicy: IfNotPresent`):

   ```powershell
   .\src\infra\docker\deploy.bat
   ```

5. Optional, for gated models only: `kubectl -n local-models create secret generic hf-token --from-literal=token=<token>`

Stop the `docker run` from `src/bin/run-Qwen3-14B-AWQ.ps1` first: it holds the GPU and port 8987.

## Deploy with raw manifests

```powershell
kubectl apply -k src/infra/k8s/mcp-server
kubectl apply -k src/infra/k8s/llm-server
```

Remove: `kubectl delete -k src/infra/k8s/llm-server` and `kubectl delete -k src/infra/k8s/mcp-server`.

## Deploy with Helm

```powershell
helm upgrade --install mcp-server src/infra/helm/mcp-server -n local-models --create-namespace
helm upgrade --install llm-server src/infra/helm/llm-server -n local-models
```

Remove: `helm uninstall llm-server -n local-models` and `helm uninstall mcp-server -n local-models`.
Use one method or the other, not both: they create the same objects.

## Check

```powershell
kubectl -n local-models get pods,svc
kubectl -n local-models logs -f deploy/llm-server
curl http://localhost:8987/v1/models
kubectl -n local-models exec deploy/llm-server -- curl -s http://mcp-server:5000/health
```

The first llm-server start downloads the model; the startup probe allows 30 minutes.

## Notes

- `--ipc=host` from the docker script is replaced by a memory `emptyDir` on `/dev/shm` (4Gi).
- The llm-server Deployment uses the `Recreate` strategy, because there is only one GPU.
- vLLM does not call tools itself: it returns `tool_calls`, and the caller executes them against `MCP_SERVER_URL`.
- `mcp_server.py` now reads `CODE_FOLDER`, `MCP_HOST` (default `0.0.0.0`), `MCP_PORT` (5000) and `MCP_DEBUG` (false)
  from the environment; it previously listened only on `127.0.0.1`, which other pods cannot reach.
- `Werkzeug` is pinned to 2.0.3 because Flask 2.0.1 fails to import with Werkzeug 3.x.
- The Hugging Face cache path in `llm-server.yaml` / `values.yaml` contains the Windows user name: change it on another PC.
- Tests: `python -m unittest discover -s src/python` (`test_mcp_server.py`, `test_k8s_manifests.py`).
