#!/usr/bin/env bash
# Deploys every image, in order, from target/ (each image from its own folder target/<image-name>).
# Order: namespace (k8s), vector-db-server, auth-server, embedding-server, llm-server, mcp-server, web-server.
# Every image must be built first (src/<image-name>/build-<image-name>.sh) and the model files preloaded
# (target/llm-server/preload-llm-server.sh, target/embedding-server/preload-embedding-server.sh).
# Docs: docs/dev/k8s-deployment/k8s-deployment-en-GB.md
# Usage: ./deploy-all.sh [--mode helm|k8s] [--registry HOST[:PORT]] [--namespace NAME]
#        (the same options are passed to every deploy script)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
bash "$HERE/k8s/deploy-k8s.sh"
for name in vector-db-server auth-server embedding-server llm-server mcp-server web-server; do
    script="$HERE/$name/deploy-$name.sh"
    [ -f "$script" ] || { echo "$script not found: build the $name first (src/$name/build-$name.sh)" >&2; exit 1; }
    bash "$script" "$@"
done
echo "All images deployed. Next: startup-all.sh"
