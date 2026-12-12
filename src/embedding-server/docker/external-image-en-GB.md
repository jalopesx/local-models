# embedding-server: external image

The `embedding-server` has no Dockerfile: it runs the public Hugging Face Text Embeddings Inference (TEI) image, CPU build.

| | |
|---|---|
| Image | `ghcr.io/huggingface/text-embeddings-inference` |
| Tag | `cpu-1.10.1` (set in the root `pom.xml`: `embedding-server.image.tag`) |
| Registry | GitHub Container Registry |
| Model | `BAAI/bge-m3` (1024 dimensions), preloaded on the host by `preload-embedding-server.ps1` (the server runs offline) |

`build-embedding-server.ps1` pulls the image into Docker Desktop and writes `target/embedding-server/embedding-server-location.md`.
See `docs/dev/embedding-server/embedding-server-en-GB.md`.
