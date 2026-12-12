#!/usr/bin/env bash
# Downloads the container image and the model files of the llm-server, so that it can then run
# with no internet access. Run once, before the first deployment (and again only to change the model or the image).
#   - Pulls the vLLM image into the local Docker engine.
#   - Downloads Qwen/Qwen3-14B-AWQ (all files) into the Hugging Face cache folder, which the pod mounts from the host.
# The download runs inside the vLLM image (it already contains huggingface_hub): nothing is installed on the host.
# Run it from target/llm-server (the build writes the image version into this copy).
# Usage: ./preload-llm-server.sh [--cache-dir DIR]   (default: $HOME/.cache/huggingface)
set -euo pipefail
CACHE_DIR="$HOME/.cache/huggingface"
LLM_IMAGE="@llm-server.image@"
LLM_MODEL="Qwen/Qwen3-14B-AWQ"
while [ $# -gt 0 ]; do
    case "$1" in
        --cache-dir) CACHE_DIR="$2"; shift 2 ;;
        *) echo "Unknown argument: $1" >&2; exit 2 ;;
    esac
done
mkdir -p "$CACHE_DIR"
echo "Pulling $LLM_IMAGE"
docker pull "$LLM_IMAGE"
echo "Downloading $LLM_MODEL into $CACHE_DIR"
docker run --rm --entrypoint python3 -e "LLM_MODEL=$LLM_MODEL" -v "$CACHE_DIR:/root/.cache/huggingface" "$LLM_IMAGE" \
    -c "import os; from huggingface_hub import snapshot_download; print('LLM model:', snapshot_download(os.environ['LLM_MODEL']))"
echo "Done. The llm-server can now run offline."
