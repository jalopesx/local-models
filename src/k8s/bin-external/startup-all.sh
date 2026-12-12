#!/usr/bin/env bash
# Starts every image, in order, and waits until each one is ready (vector-db-server, auth-server, embedding-server, llm-server, mcp-server, web-server).
# Runs target/<image-name>/startup-<image-name>.sh for every image; stops at the first one that fails.
# Docs: docs/dev/k8s-deployment/k8s-deployment-en-GB.md
# Usage: ./startup-all.sh [--namespace NAME]
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for name in vector-db-server auth-server embedding-server llm-server mcp-server web-server; do
    bash "$HERE/$name/startup-$name.sh" "$@"
done
echo "All images started."
