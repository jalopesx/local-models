# Kubernetes Deployment (Docker Desktop)

Six images run in the `local-models` namespace of the Docker Desktop Kubernetes cluster, on one PC (RTX 5060). Each image has its own source folder `src/<image-name>/`, its own build output `target/<image-name>/` and its own document. This document covers what is common to all of them: the cluster prerequisites, the order, and the scripts that build, deploy and start everything.

| Image | Image (version: root `pom.xml`) | Kubernetes Service | Address | Document |
|---|---|---|---|---|
| `vector-db-server` | `pgvector/pgvector` (PostgreSQL 18 + pgvector, external) | `ClusterIP` 5432 | inside the cluster only | [vector-db-server](../vector-db-server/vector-db-server-en-GB.md) |
| `auth-server` | `auth-server` (built locally: Keycloak, realm `local-models`) | `LoadBalancer` 8180 → 8080 | `http://localhost:8180` | [auth-server](../auth-server/auth-server-en-GB.md) |
| `embedding-server` | `ghcr.io/huggingface/text-embeddings-inference` (bge-m3, CPU, external) | `ClusterIP` 8080 | inside the cluster only | [embedding-server](../embedding-server/embedding-server-en-GB.md) |
| `llm-server` | `vllm/vllm-openai` (Qwen3-14B-AWQ, GPU, external) | `ClusterIP` 8000 | inside the cluster only (`kubectl port-forward` from the PC) | [llm-server](../llm-server/llm-server-en-GB.md) |
| `mcp-server` | `mcp-server` (built locally: MCP tools, administration API, OCR) | `ClusterIP` 5000 | inside the cluster only | [mcp-server](../mcp-server/mcp-server-en-GB.md) |
| `web-server` | `web-server` (built locally: Spring Boot + React) | `LoadBalancer` 8080 | `http://localhost:8080` | [web-server](../web-server/web-server-en-GB.md) |

The console chat apps run on the PC: [chat-apps](../chat-apps/chat-apps-en-GB.md). The full architecture: [architecture](../architecture/architecture-en-GB.md).

## Folders and scripts

| Where | What |
|---|---|
| `src/<image-name>/build-<image-name>.ps1` / `.sh` | builds one image with Maven (`mvn -pl src/<image-name> -am -Pimage package`) |
| `target/<image-name>/` | build output: `helm/`, `k8s/` (image versions written in), scripts, `<image-name>-location.md` (where the image is in Docker Desktop, with its date), jars |
| `target/<image-name>/deploy-<image-name>.ps1` / `.sh` | deploys one image (Helm by default, `-Mode k8s` for the raw manifests, `-Registry` for another cluster); not part of the Maven build |
| `target/<image-name>/startup-<image-name>.ps1` / `.sh` | starts one image and waits until it is ready |
| `src/k8s/` → `target/k8s/` | cluster-wide objects: the namespace (`k8s/namespace`), `deploy-k8s.*`, `block-published-ports.ps1` |
| `target/deploy-all.*`, `target/startup-all.*`, `target/stop-all.*` | deploy, start or stop all six services |

Image versions are set in one place, the properties `<image-name>.image.repository` and `<image-name>.image.tag` of the root `pom.xml`. The charts, manifests and scripts in `src/` hold placeholders (`@web-server.image@`); the copies in `target/` have the values, so deploy from `target/`, never from `src/`. The images are not saved to disk: they stay in Docker Desktop's image store (`imagePullPolicy: IfNotPresent`).

## Prerequisites

1. Docker Desktop → Settings → Kubernetes → *Enable Kubernetes* with the **kubeadm** provisioning method (the `/run/desktop/mnt/host/c` host paths are for that mode; Docker Desktop's *kind* mode does not see them).
2. `kubectl config use-context docker-desktop`; `helm` on the `PATH` for the Helm mode.
3. GPU: the NVIDIA driver for Windows with WSL support (`nvidia-smi`). Nothing to install in Kubernetes (see the [llm-server](../llm-server/llm-server-en-GB.md) document). If an older install added the NVIDIA device plugin (`nvidia-device-plugin-daemonset` in `kube-system`), it is no longer needed.
4. Docker Desktop memory: at least 24 GB (`.wslconfig`, `memory=24GB`), for the embedding-server.
5. Build tools: JDK 26, Maven 3.9+, Node.js (LTS).
6. Block the published ports from the network (once per PC, in a PowerShell window opened with *Run as administrator*). Docker Desktop publishes the `LoadBalancer` services (8180, 8080) on all network interfaces; this rule keeps them reachable only from the PC:

   ```powershell
   .\target\k8s\block-published-ports.ps1
   ```

   Check: `Get-NetFirewallRule -DisplayName "local-models: block inbound to published ports"`. Remove: `.\target\k8s\block-published-ports.ps1 -Remove`.

   > **Known issue ([#11](https://github.com/jalopesx/local-models/issues/11)):** the rule has not been applied on the development PC yet, so port 8180 can still be reached from the local network there.

## Build everything

```powershell
.\src\k8s\build-k8s.ps1
.\src\vector-db-server\build-vector-db-server.ps1
.\src\auth-server\build-auth-server.ps1
.\src\embedding-server\build-embedding-server.ps1
.\src\llm-server\build-llm-server.ps1
.\src\mcp-server\build-mcp-server.ps1
.\src\web-server\build-web-server.ps1
```

Or in one Maven run: `mvn -Pimage package` from the repository root. Then, once, preload the model files (the only step that needs the internet besides pulling images):

```powershell
.\target\llm-server\preload-llm-server.ps1
.\target\embedding-server\preload-embedding-server.ps1
```

## Deploy and start everything

```powershell
.\target\deploy-all.ps1                    # Helm; -Mode k8s for the raw manifests; -AdminUsername <name> for the first administrator
.\target\startup-all.ps1
```

Order: namespace, `vector-db-server`, `auth-server`, `embedding-server`, `llm-server`, `mcp-server`, `web-server`. The deploy scripts create the database and auth-server Secrets (random values, never printed; existing Secrets are kept). The startup scripts wait for each image and run the smoke tests of the `llm-server` and `embedding-server`. Use one mode only: Helm and the raw manifests create the same objects.

Linux/macOS: the same scripts with `.sh` (run them with `bash`; `block-published-ports` is Windows only).

### Another cluster

Push the images to a registry the cluster can reach and deploy from there:

```powershell
.\target\deploy-all.ps1 -Registry registry.example.local:5000
```

Every deploy script tags its image as `<registry>/<repository>:<tag>`, pushes it, and deploys with that name (Helm `--set image.repository=...`, or a kustomize overlay `target/<image-name>/k8s-registry` in `-Mode k8s`). Check the host paths (code folder, Hugging Face cache, backups) and the GPU mode first (see the image documents).

## Stop and restart the services

From the repository root, run `.\target\stop-all.ps1` in PowerShell or `bash target/stop-all.sh` in Bash. Both use the current Kubernetes context and the `local-models` namespace by default. To select a different namespace, pass `-Namespace NAME` or `--namespace NAME` respectively.

The script scales each workload to zero replicas in reverse startup order. It waits up to 600 seconds for each service's pods to terminate before proceeding. If scaling or waiting fails, the script exits with an error. Once the issue is resolved, run it again to finish stopping the services.

The PostgreSQL StatefulSet stops last. The persistent volume claim, database data and Secrets remain in place. Run `.\target\startup-all.ps1` or `bash target/startup-all.sh` to restart the services.

## Check

```powershell
kubectl -n local-models get pods,svc
kubectl -n local-models logs -f deploy/llm-server
```

## Remove

- One image: `helm uninstall <image-name> -n local-models`, or `kubectl delete -k target/<image-name>/k8s` in the raw-manifest mode. This keeps the database volume and the Secrets.

> **Warning:** `kubectl delete -k target/k8s/k8s/namespace` (or `kubectl delete namespace local-models`) deletes **everything** in the namespace: all images, the Secrets with the database passwords and the database volume with all its data. It cannot be undone. Use it only to erase the whole installation. This is why the namespace has its own kustomization, never included in an image's.

## Notes

- Volumes on the PC (Docker Desktop exposes `C:` at `/run/desktop/mnt/host/c`): code folder `C:\work\local-models\src` (mcp-server), Hugging Face cache `%USERPROFILE%\.cache\huggingface` (llm-server, embedding-server; the path contains the Windows user name: change it on another PC), backups `C:\work\local-models-backups` (web-server and its Jobs), database volume `data-vector-db-server-0`.
- `NetworkPolicy` manifests are not enforced on Docker Desktop (no network plugin supports them): every component authenticates its callers and internal services are `ClusterIP` only.
- Tests: `mvn verify` (Java and front end); `python -m unittest discover -s src/<image-name>/python/tests` for each folder with unit tests (install `src/mcp-server/python/requirements-test.txt`; `src/k8s/python/tests` checks every chart and manifest and needs `helm`); integration tests: `-p "itest_*.py"` in the same folders (need Docker).
