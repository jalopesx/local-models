#!/usr/bin/env bash
# Starts the embedding-server pods (deployed by deploy-embedding-server.sh) and waits until they are ready.
# Scales the deployment to 1 replica if it was stopped (0 replicas), then waits for the rollout
# (at most --timeout seconds).
# Then runs smoke-test-embedding-server.sh (exits with code 1 if it fails).
# Docs: docs/dev/embedding-server/embedding-server-en-GB.md
# Usage: ./startup-embedding-server.sh [--namespace NAME] [--timeout SECONDS]
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKLOAD="deployment/embedding-server"
NAMESPACE="local-models"
TIMEOUT=600

while [ $# -gt 0 ]; do
    case "$1" in
        --namespace) NAMESPACE="$2"; shift 2 ;;
        --timeout) TIMEOUT="$2"; shift 2 ;;
        *) echo "Unknown argument: $1" >&2; exit 2 ;;
    esac
done

if ! REPLICAS="$(kubectl -n "$NAMESPACE" get "$WORKLOAD" -o 'jsonpath={.spec.replicas}' 2> /dev/null)"; then
    echo "$WORKLOAD is not deployed in the namespace $NAMESPACE: run deploy-embedding-server.sh first" >&2
    exit 1
fi
if [ "$REPLICAS" = "0" ]; then
    kubectl -n "$NAMESPACE" scale "$WORKLOAD" --replicas=1
fi
kubectl -n "$NAMESPACE" rollout status "$WORKLOAD" --timeout="${TIMEOUT}s"
bash "$HERE/smoke-test-embedding-server.sh" --namespace "$NAMESPACE"
echo "embedding-server ready: ClusterIP only (port 8080), reached by the mcp-server."
