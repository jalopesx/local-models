#!/usr/bin/env bash
# Starts the vector-db-server pods (deployed by deploy-vector-db-server.sh) and waits until they are ready.
# Scales the statefulset to 1 replica if it was stopped (0 replicas), then waits for the rollout
# (at most --timeout seconds).
# Docs: docs/dev/vector-db-server/vector-db-server-en-GB.md
# Usage: ./startup-vector-db-server.sh [--namespace NAME] [--timeout SECONDS]
set -euo pipefail
WORKLOAD="statefulset/vector-db-server"
NAMESPACE="local-models"
TIMEOUT=300

while [ $# -gt 0 ]; do
    case "$1" in
        --namespace) NAMESPACE="$2"; shift 2 ;;
        --timeout) TIMEOUT="$2"; shift 2 ;;
        *) echo "Unknown argument: $1" >&2; exit 2 ;;
    esac
done

if ! REPLICAS="$(kubectl -n "$NAMESPACE" get "$WORKLOAD" -o 'jsonpath={.spec.replicas}' 2> /dev/null)"; then
    echo "$WORKLOAD is not deployed in the namespace $NAMESPACE: run deploy-vector-db-server.sh first" >&2
    exit 1
fi
if [ "$REPLICAS" = "0" ]; then
    kubectl -n "$NAMESPACE" scale "$WORKLOAD" --replicas=1
fi
kubectl -n "$NAMESPACE" rollout status "$WORKLOAD" --timeout="${TIMEOUT}s"

echo "vector-db-server ready: ClusterIP only (port 5432), reached by the mcp-server, web-server and auth-server."
