# llm-server

## Purpose

The `llm-server` is the language model of local-models: vLLM serving `Qwen/Qwen3-14B-AWQ` on the GPU, with an OpenAI-compatible API (`/v1/chat/completions`, `/v1/models`). It answers the chat requests of the `web-server` and returns tool calls (`tool_calls`); it never runs tools itself and never accesses the internet.

## Content and structure

The image is external and used as it is: `vllm/vllm-openai` (tag in the root `pom.xml`: `llm-server.image.tag`). See `src/llm-server/docker/external-image-en-GB.md`.

The model is not in the image: its files are preloaded on the host into `%USERPROFILE%\.cache\huggingface` and mounted read-only at `/root/.cache/huggingface` (`HF_HUB_OFFLINE=1`). vLLM flags: `--max-model-len 8192`, `--max-num-seqs 1`, `--gpu-memory-utilization 0.80`, `--enable-prefix-caching`, `--enable-auto-tool-choice --tool-call-parser hermes`, `--reasoning-parser deepseek_r1`.

```text
src/llm-server/
├── pom.xml                        Maven module (-Pimage: docker pull + location file)
├── build-llm-server.ps1/.sh       build of this folder
├── docker/external-image-en-GB.md which external image is used
├── helm/  k8s/                    Helm chart and raw manifests (Deployment with Recreate strategy, Service)
└── bin-external/                  copied to target/llm-server:
    ├── deploy-llm-server.*        deploy
    ├── startup-llm-server.*       startup (runs the smoke test)
    ├── preload-llm-server.*       image and model files, before the first deployment (needs the internet)
    ├── smoke-test-llm-server.*    checks /v1/models
    └── run-Qwen3-14B-AWQ.ps1      legacy: the same model with plain "docker run", outside Kubernetes
```

## Network

| Port | Where | Exposed as |
|---|---|---|
| 8000 | container (HTTP, OpenAI API) | Service `llm-server`, `ClusterIP` 8000: `http://llm-server.local-models.svc.cluster.local:8000/v1` |

- **Inbound:** the `web-server` (chat). From the PC, for the console chat apps: `kubectl -n local-models port-forward svc/llm-server 8987:8000` (keep it running while chatting).
- **Outbound:** none. The pod gets the mcp-server address in `MCP_SERVER_URL`, but the `web-server` is the one that runs the tool calls.

## Build

```powershell
.\src\llm-server\build-llm-server.ps1
```

It runs `mvn -pl src/llm-server -am -Pimage package`: copies `helm/`, `k8s/` and `bin-external/` to `target/llm-server/` (image version from the `pom.xml`), pulls the vLLM image into Docker Desktop and writes `target/llm-server/llm-server-location.md` (image name, ID and when it was uploaded to Docker Desktop).

Then, once (and again only to change the model or the image), preload the model files. This is the only step that needs the internet:

```powershell
.\target\llm-server\preload-llm-server.ps1
```

It downloads `Qwen/Qwen3-14B-AWQ` (about 10 GB) inside the vLLM image. Files already in the cache are not downloaded again.

## Deploy

GPU on Docker Desktop: nothing to install, but the NVIDIA driver for Windows with WSL support must be present (`nvidia-smi`). The pod mounts the WSL 2 GPU (`/dev/dxg` and `/usr/lib/wsl`) and is **privileged** (decision D27). On a cluster with the NVIDIA device plugin, use the Helm chart with `--set gpu.mode=devicePlugin` (the pod then asks for `nvidia.com/gpu` and is not privileged).

From `target/llm-server`:

```powershell
.\deploy-llm-server.ps1                # Helm (default); -Mode k8s for the raw manifests; -Registry host:port for another cluster
```

The cache path in `helm/values.yaml` and `k8s/llm-server.yaml` contains the Windows user name: change it on another PC. Stop any model started with `run-Qwen3-14B-AWQ.ps1` first: both cannot fit on the GPU.

## Startup

```powershell
.\startup-llm-server.ps1
```

Scales the Deployment to 1 replica if needed and waits until it is ready (at most 1800 s; loading the model takes about 3 to 5 minutes, the startup probe allows 10), then runs `smoke-test-llm-server.ps1`: `/v1/models` must list `Qwen/Qwen3-14B-AWQ`.

## Error fix

| Symptom | Cause and fix |
|---|---|
| Log: `Found no NVIDIA driver` | The NVIDIA driver for Windows is missing, or Docker Desktop was not restarted after installing it. |
| Log: CUDA out of memory | Another process holds the GPU (for example the `docker run` of `run-Qwen3-14B-AWQ.ps1`): stop it. |
| Pod fails, log mentions a missing file or `offline` | The model files are not in the cache: run `preload-llm-server.ps1`. |
| Startup times out | Check `kubectl -n local-models logs deploy/llm-server`; on a slow disk loading takes longer: run `startup-llm-server.ps1 -TimeoutSeconds 3600`. |
| Chat app: connection refused on 8987 | The port-forward is not running: `kubectl -n local-models port-forward svc/llm-server 8987:8000`. |

## FAQ

**Why only one sequence at a time?** One GPU with 16 GiB: `--max-num-seqs 1` keeps the memory for the 8192-token context. The Deployment uses the `Recreate` strategy for the same reason (no second pod during an update).

**Why is `--ipc=host` missing?** It is replaced by a memory `emptyDir` on `/dev/shm` (4 Gi).

**How do I skip the model's reasoning?** Append `/no_think` to a message.

**Tests:** the manifest and chart checks (including `gpu.mode=devicePlugin`) are in `src/k8s/python/tests`. The `web-server` tests use a scripted fake llm-server.
