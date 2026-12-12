# embedding-server

## Purpose

The `embedding-server` turns text into vectors (embeddings) for the knowledge base, inside the cluster: the model `BAAI/bge-m3` (multilingual, 1024 dimensions) on the CPU. The `mcp-server` calls it for every chunk of an uploaded document and for every search query. No document content or query leaves the cluster.

## Content and structure

The image is external and used as it is: Hugging Face Text Embeddings Inference, CPU build (`ghcr.io/huggingface/text-embeddings-inference`, tag in the root `pom.xml`: `embedding-server.image.tag`). See `src/embedding-server/docker/external-image-en-GB.md`.

The model is not in the image: its files are preloaded on the host into `%USERPROFILE%\.cache\huggingface\hub` and mounted read-only at `/data`. The server runs offline and never downloads anything (`HF_HUB_OFFLINE=1`).

```text
src/embedding-server/
├── pom.xml                           Maven module (-Pimage: docker pull + location file)
├── build-embedding-server.ps1/.sh    build of this folder
├── docker/external-image-en-GB.md    which external image is used
├── helm/  k8s/                       Helm chart and raw manifests (Deployment, Service)
└── bin-external/                     copied to target/embedding-server:
    ├── deploy-embedding-server.*     deploy
    ├── startup-embedding-server.*    startup (runs the smoke test)
    ├── preload-embedding-server.*    image and model files, before the first deployment (needs the internet)
    └── smoke-test-embedding-server.* checks /v1/embeddings
```

## Network

| Port | Where | Exposed as |
|---|---|---|
| 8080 | container (HTTP) | Service `embedding-server`, `ClusterIP` 8080: `http://embedding-server.local-models.svc.cluster.local:8080` |

- **Inbound:** only the `mcp-server` (`POST /embed`; also OpenAI-compatible `POST /v1/embeddings`).
- **Outbound:** none (the model is preloaded).
- From the PC: `kubectl -n local-models port-forward svc/embedding-server 18080:8080` (the smoke test does it).

## Build

```powershell
.\src\embedding-server\build-embedding-server.ps1
```

It runs `mvn -pl src/embedding-server -am -Pimage package`: copies `helm/`, `k8s/` and `bin-external/` to `target/embedding-server/` (image version from the `pom.xml`), pulls the image into Docker Desktop and writes `target/embedding-server/embedding-server-location.md` (image name, ID and when it was uploaded to Docker Desktop).

Then, once (and again only to change the model or the image), preload the model files. This is the only step that needs the internet:

```powershell
.\target\embedding-server\preload-embedding-server.ps1
```

It downloads only the files the CPU server uses (ONNX weights, tokenizer and configuration, about 2.2 GB), in a disposable Python container. Files already in the cache are not downloaded again.

## Deploy

From `target/embedding-server`:

```powershell
.\deploy-embedding-server.ps1                # Helm (default); -Mode k8s for the raw manifests; -Registry host:port for another cluster
```

The cache path in `helm/values.yaml` and `k8s/embedding-server.yaml` contains the Windows user name (`/run/desktop/mnt/host/c/Users/<user>/.cache/huggingface/hub`): change it on another PC.

## Startup

```powershell
.\startup-embedding-server.ps1
```

Scales the Deployment to 1 replica if needed, waits until it is ready (a few seconds), then runs `smoke-test-embedding-server.ps1`: `POST /v1/embeddings` must return one vector of 1024 values.

## Error fix

| Symptom | Cause and fix |
|---|---|
| Pod fails, log mentions a missing file or `offline` | The model files are not in the cache: run `preload-embedding-server.ps1`. |
| Pod `OOMKilled` | bge-m3 on the ONNX CPU backend uses about 12 GiB (limit 14 GiB). Give Docker Desktop at least 24 GB (`.wslconfig`, `memory=24GB`). |
| Pod `Pending`, `Insufficient memory` | Same as above: the node does not have the memory the pod requests. |
| Smoke test: wrong number of values | Another model is in the cache path or the `--model-id` was changed: it must be `BAAI/bge-m3` (1024 dimensions, the size of the vector column). |
| `The image ... is not in Docker Desktop` | Run `build-embedding-server.ps1` (or `preload-embedding-server.ps1`). |

## FAQ

**Why the CPU and not the GPU?** The GPU is used by the `llm-server` (about 12.7 of 16 GiB); embeddings on the CPU are fast enough for the uploads and searches.

**Can I change the embedding model?** Only with one of the same size (1024), or after changing the vector column of the `knowledge` database and re-uploading every document.

**Tests:** the manifest and chart checks are in `src/k8s/python/tests`. The integration tests of the `mcp-server` and `web-server` use a fake embedding-server.
