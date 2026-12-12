#!/usr/bin/env bash
# Smoke test of the embedding-server running in the cluster.
# Opens a kubectl port-forward to the service (ClusterIP only), then:
#   - POST /v1/embeddings must return one vector of 1024 values.
# The port-forward is always stopped. Exits with code 1 if the check fails. Run by startup-embedding-server.sh.
# Needs curl. Usage: ./smoke-test-embedding-server.sh [--namespace NAME] [--local-port PORT]
set -euo pipefail
NAMESPACE="local-models"
LOCAL_PORT=18080
while [ $# -gt 0 ]; do
    case "$1" in
        --namespace) NAMESPACE="$2"; shift 2 ;;
        --local-port) LOCAL_PORT="$2"; shift 2 ;;
        *) echo "Unknown argument: $1" >&2; exit 2 ;;
    esac
done

kubectl -n "$NAMESPACE" port-forward "svc/embedding-server" "$LOCAL_PORT:8080" > /dev/null 2>&1 &
FORWARD=$!
trap 'kill "$FORWARD" 2> /dev/null || true' EXIT
for _ in $(seq 1 40); do
    if curl -s -o /dev/null "http://127.0.0.1:$LOCAL_PORT/"; then break; fi
    sleep 0.5
done
BASE="http://127.0.0.1:$LOCAL_PORT"

EXPECTED_DIMENSIONS=1024
if ! ANSWER="$(curl -sf -H 'Content-Type: application/json' -d '{"input": "A base de conhecimento corre localmente."}' "$BASE/v1/embeddings")"; then
    echo "FAIL embedding-server: POST /v1/embeddings did not answer" >&2
    exit 1
fi
# Values of the first vector: the text between "embedding":[ and the next ], one comma between values.
VALUES="$(printf '%s' "$ANSWER" | sed -n 's/.*"embedding":\[\([^]]*\)\].*/\1/p' | tr ',' '\n' | grep -c . || true)"
if [ "$VALUES" = "$EXPECTED_DIMENSIONS" ]; then
    echo "OK   embedding-server: /v1/embeddings returned $VALUES values"
    echo "Smoke test of the embedding-server passed"
else
    echo "FAIL embedding-server: /v1/embeddings returned $VALUES values (expected $EXPECTED_DIMENSIONS)" >&2
    exit 1
fi
