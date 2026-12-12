#!/usr/bin/env bash
# Downloads the container image and the model files of the embedding-server, so that it can then run
# with no internet access. Run once, before the first deployment (and again only to change the model or the image).
#   - Pulls the Text Embeddings Inference image into the local Docker engine.
#   - Downloads BAAI/bge-m3 (only the files the CPU embedding server uses: ONNX weights, tokenizer and configuration)
#     into the Hugging Face cache folder, which the pod mounts from the host.
# The download runs in a disposable Python container (huggingface_hub is installed there): nothing is installed on the host.
# Run it from target/embedding-server (the build writes the image version into this copy).
# Usage: ./preload-embedding-server.sh [--cache-dir DIR]   (default: $HOME/.cache/huggingface)
set -euo pipefail
CACHE_DIR="$HOME/.cache/huggingface"
EMBEDDING_IMAGE="@embedding-server.image@"
EMBEDDING_MODEL="BAAI/bge-m3"
DOWNLOAD_IMAGE="python:3.12-slim-trixie"
while [ $# -gt 0 ]; do
    case "$1" in
        --cache-dir) CACHE_DIR="$2"; shift 2 ;;
        *) echo "Unknown argument: $1" >&2; exit 2 ;;
    esac
done
mkdir -p "$CACHE_DIR"
echo "Pulling $EMBEDDING_IMAGE"
docker pull "$EMBEDDING_IMAGE"
echo "Downloading $EMBEDDING_MODEL into $CACHE_DIR"
docker run --rm -e "EMBEDDING_MODEL=$EMBEDDING_MODEL" -e HF_HOME=/root/.cache/huggingface -v "$CACHE_DIR:/root/.cache/huggingface" "$DOWNLOAD_IMAGE" \
    sh -c "pip install --quiet --no-cache-dir huggingface_hub && python -c \"import os; from huggingface_hub import snapshot_download; print('Embedding model:', snapshot_download(os.environ['EMBEDDING_MODEL'], allow_patterns=['config.json', 'config_sentence_transformers.json', 'sentence_bert_config.json', 'modules.json', 'tokenizer.json', 'tokenizer_config.json', 'special_tokens_map.json', '1_Pooling/*', 'onnx/model.onnx', 'onnx/model.onnx_data']))\""
echo "Done. The embedding-server can now run offline."
