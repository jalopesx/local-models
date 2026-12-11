# Kubernetes Deployment (Docker Desktop)

Three services in the `local-models` namespace of the Docker Desktop Kubernetes cluster, on one PC (RTX 5060):

| Service | Image | Kubernetes Service | Address |
|---|---|---|---|
| `llm-server` | `vllm/vllm-openai:latest` (Qwen/Qwen3-14B-AWQ) | `LoadBalancer` 8987 → 8000 | `http://localhost:8987/v1` (from the PC) |
| `mcp-server` | `mcp-server:1.0` (built locally) | `ClusterIP` 5000 | `http://mcp-server.local-models.svc.cluster.local:5000` (inside the cluster only) |
| `vector-db-server` | `pgvector/pgvector:1.0.0-pg18-trixie` (PostgreSQL 18 + pgvector) | `ClusterIP` 5432 | `vector-db-server.local-models.svc.cluster.local:5432` (inside the cluster only) |

The `llm-server` pod gets the mcp-server address in the `MCP_SERVER_URL` environment variable.

Volumes (Docker Desktop exposes `C:` at `/run/desktop/mnt/host/c`):

- mcp-server: `C:\work\local-models\src` → `/app/code_folder` (`CODE_FOLDER`)
- llm-server: `%USERPROFILE%\.cache\huggingface` → `/root/.cache/huggingface` (model cache, survives restarts)
- vector-db-server: persistent volume claim `data-vector-db-server-0` (10 Gi, storage class `hostpath`) → `/var/lib/postgresql`

Files:

- Raw manifests: `src/infra/k8s/namespace/`, `src/infra/k8s/vector-db-server/`, `src/infra/k8s/mcp-server/`, `src/infra/k8s/llm-server/` (with a `kustomization.yaml` each)
- Helm charts: `src/infra/helm/vector-db-server/`, `src/infra/helm/mcp-server/`, `src/infra/helm/llm-server/`
- Database initialisation: `config/vector-db-server/` (`initdb/10-databases.sh`, `pg_hba.conf`). The raw manifests and the Helm chart each keep a copy in their `files/` folder; after changing a file in `config/`, copy it to both (the tests fail while they differ).
- Deploy scripts (all services): `src/infra/k8s/deploy.bat`, `src/infra/helm/deploy.bat`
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

5. Database passwords: create the six Secrets `vector-db-postgres`, `vector-db-mcp`, `vector-db-webapp`, `vector-db-keycloak`, `vector-db-backup` and `vector-db-restore` (key `password`, random values, never printed, never in Git):

   ```powershell
   .\src\bin\create-vector-db-secrets.ps1
   ```

   The script creates the namespace if needed and never changes an existing Secret.

6. Optional, for gated models only: `kubectl -n local-models create secret generic hf-token --from-literal=token=<token>`

Stop the `docker run` from `src/bin/run-Qwen3-14B-AWQ.ps1` first: it holds the GPU and port 8987.

## Deploy with raw manifests

```powershell
kubectl apply -k src/infra/k8s/namespace
kubectl apply -k src/infra/k8s/vector-db-server
kubectl apply -k src/infra/k8s/mcp-server
kubectl apply -k src/infra/k8s/llm-server
```

The namespace has its own folder (`src/infra/k8s/namespace/`), so removing a service never removes the namespace.

Remove a service: `kubectl delete -k src/infra/k8s/llm-server`, `kubectl delete -k src/infra/k8s/mcp-server` or `kubectl delete -k src/infra/k8s/vector-db-server`. This keeps the database volume and the Secrets (see [vector-db-server](#vector-db-server)).

> **Warning:** `kubectl delete -k src/infra/k8s/namespace` (or `kubectl delete namespace local-models`) deletes **everything** in the namespace: all services, the Secrets with the database passwords and the database volume with all its data. It cannot be undone. Use it only to erase the whole installation.

## Deploy with Helm

```powershell
helm upgrade --install vector-db-server src/infra/helm/vector-db-server -n local-models --create-namespace
helm upgrade --install mcp-server src/infra/helm/mcp-server -n local-models
helm upgrade --install llm-server src/infra/helm/llm-server -n local-models
```

Remove: `helm uninstall llm-server -n local-models`, `helm uninstall mcp-server -n local-models` and `helm uninstall vector-db-server -n local-models`.
Use one method or the other, not both: they create the same objects.

## Check

```powershell
kubectl -n local-models get pods,svc
kubectl -n local-models logs -f deploy/llm-server
curl http://localhost:8987/v1/models
kubectl -n local-models exec deploy/llm-server -- curl -s http://mcp-server:5000/health
kubectl -n local-models exec statefulset/vector-db-server -- psql -U postgres -c "\l"
```

The last command lists the databases `knowledge`, `webapp`, `keycloak` and `template_vector`. It uses the local socket inside the pod: the `postgres` superuser has no network access.

## vector-db-server

- **Users:** `mcp` → `knowledge`, `webapp` → `webapp`, `keycloak` → `keycloak`, each only on its own database; `backup` reads the three databases and cannot write; `restore` can drop and recreate them. Any other combination is rejected by `pg_hba.conf`.
- **Data:** the volume `data-vector-db-server-0` is kept when the pod or the StatefulSet is deleted, by `kubectl delete -k src/infra/k8s/vector-db-server` and by `helm uninstall vector-db-server`. It is deleted (with all data, irreversibly) only by `kubectl -n local-models delete pvc data-vector-db-server-0` or by deleting the `local-models` namespace.
- **Passwords are read only on the first start** (empty volume). Changing a Secret later does not change the database password. To change one, change it in the database first, then update the Secret and restart the component that uses it:

  ```powershell
  kubectl -n local-models exec -it statefulset/vector-db-server -- psql -U postgres -c "\password mcp"
  ```

- **Connect from the PC (development only):**

  ```powershell
  kubectl -n local-models port-forward svc/vector-db-server 5432:5432
  ```

- **Tests:** `python -m unittest discover -s src/python -p "itest_*.py"` starts a disposable container with `config/vector-db-server` and checks every user's access rules (needs Docker).

The first llm-server start downloads the model; the startup probe allows 30 minutes.

## Notes

- `--ipc=host` from the docker script is replaced by a memory `emptyDir` on `/dev/shm` (4Gi).
- The llm-server Deployment uses the `Recreate` strategy, because there is only one GPU.
- vLLM does not call tools itself: it returns `tool_calls`, and the caller executes them against `MCP_SERVER_URL`.
- `mcp_server.py` now reads `CODE_FOLDER`, `MCP_HOST` (default `0.0.0.0`), `MCP_PORT` (5000) and `MCP_DEBUG` (false)
  from the environment; it previously listened only on `127.0.0.1`, which other pods cannot reach.
- `Werkzeug` is pinned to 2.0.3 because Flask 2.0.1 fails to import with Werkzeug 3.x.
- The Hugging Face cache path in `llm-server.yaml` / `values.yaml` contains the Windows user name: change it on another PC.
- Tests: `python -m unittest discover -s src/python` (`test_mcp_server.py`, `test_k8s_manifests.py`; needs Flask and PyYAML, and `helm` for the chart tests). Integration tests: `python -m unittest discover -s src/python -p "itest_*.py"` (needs Docker).
