# llm-server: external image

The `llm-server` has no Dockerfile: it runs the public vLLM image as it is.

| | |
|---|---|
| Image | `vllm/vllm-openai` |
| Tag | `v0.34.0` (set in the root `pom.xml`: `llm-server.image.tag`) |
| Registry | Docker Hub |
| Model | `Qwen/Qwen3-14B-AWQ`, preloaded on the host by `preload-llm-server.ps1` (the server runs offline) |

`build-llm-server.ps1` pulls the image into Docker Desktop and writes `target/llm-server/llm-server-location.md`.
See `docs/dev/llm-server/llm-server-en-GB.md`.
