#!/usr/bin/env bash
# Smoke test of the llm-server running in the cluster.
# Opens a kubectl port-forward to the service (ClusterIP only), then:
#   - GET /v1/models must list the served model.
# The port-forward is always stopped. Exits with code 1 if the check fails. Run by startup-llm-server.sh.
# Needs curl. Usage: ./smoke-test-llm-server.sh [--namespace NAME] [--local-port PORT]
set -euo pipefail
NAMESPACE="local-models"
LOCAL_PORT=18987
while [ $# -gt 0 ]; do
    case "$1" in
        --namespace) NAMESPACE="$2"; shift 2 ;;
        --local-port) LOCAL_PORT="$2"; shift 2 ;;
        *) echo "Unknown argument: $1" >&2; exit 2 ;;
    esac
done

kubectl -n "$NAMESPACE" port-forward "svc/llm-server" "$LOCAL_PORT:8000" > /dev/null 2>&1 &
FORWARD=$!
trap 'kill "$FORWARD" 2> /dev/null || true' EXIT
for _ in $(seq 1 40); do
    if curl -s -o /dev/null "http://127.0.0.1:$LOCAL_PORT/"; then break; fi
    sleep 0.5
done
BASE="http://127.0.0.1:$LOCAL_PORT"

EXPECTED_MODEL="Qwen/Qwen3-14B-AWQ"
if ! MODELS="$(curl -sf "$BASE/v1/models")"; then
    echo "FAIL llm-server: GET /v1/models did not answer" >&2
    exit 1
fi
if printf '%s' "$MODELS" | grep -qF "\"id\":\"$EXPECTED_MODEL\""; then
    echo "OK   llm-server: /v1/models lists $EXPECTED_MODEL"
    echo "Smoke test of the llm-server passed"
else
    echo "FAIL llm-server: /v1/models does not list $EXPECTED_MODEL: $MODELS" >&2
    exit 1
fi
