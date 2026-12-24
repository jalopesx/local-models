#!/usr/bin/env bash
# Stops all six services in reverse startup order, keeping the database volume and Secrets.
# Docs: docs/dev/k8s-deployment/k8s-deployment-en-GB.md
# Usage: bash stop-all.sh [--namespace NAME]
set -euo pipefail
NAMESPACE="local-models"
if [ "$#" -gt 0 ]; then
    if [ "$#" -ne 2 ] || [ "$1" != "--namespace" ] || [ -z "$2" ]; then
        echo "Usage: bash stop-all.sh [--namespace NAME]" >&2
        exit 2
    fi
    NAMESPACE="$2"
fi

for workload in deployment/web-server deployment/mcp-server deployment/llm-server \
                deployment/embedding-server deployment/auth-server statefulset/vector-db-server; do
    name="${workload#*/}"
    echo "Stopping $name..."
    kubectl -n "$NAMESPACE" scale "$workload" --replicas=0
    kubectl -n "$NAMESPACE" wait --for=delete pods -l "app.kubernetes.io/name=$name" --timeout=600s
done
echo "All services stopped."
