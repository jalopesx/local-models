#!/usr/bin/env bash
# Creates the Kubernetes Secrets with the vector-db-server passwords (one per database user).
# For each user (postgres, mcp, webapp, keycloak, backup, restore) creates the Secret "vector-db-<user>" with a random
# password in the key "password". Existing Secrets are never changed: the database reads the passwords only on its first
# start. Passwords are generated here, sent to kubectl through standard input and never printed.
# Run by deploy-vector-db-server.sh. Usage: ./create-vector-db-secrets.sh [--namespace NAME]
set -euo pipefail
NAMESPACE="local-models"
while [ $# -gt 0 ]; do
    case "$1" in
        --namespace) NAMESPACE="$2"; shift 2 ;;
        *) echo "Unknown argument: $1" >&2; exit 2 ;;
    esac
done

random_password() {
    # 64 symbols, read from the kernel random generator.
    LC_ALL=C tr -dc 'A-Za-z0-9_-' < /dev/urandom | head -c "$1"
}

kubectl get namespace "$NAMESPACE" > /dev/null 2>&1 || kubectl create namespace "$NAMESPACE" > /dev/null

for user in postgres mcp webapp keycloak backup restore; do
    name="vector-db-$user"
    if [ -n "$(kubectl -n "$NAMESPACE" get secret "$name" --ignore-not-found -o name)" ]; then
        echo "Secret $name already exists: not changed"
        continue
    fi
    kubectl apply -f - > /dev/null <<MANIFEST
apiVersion: v1
kind: Secret
metadata:
  name: $name
  namespace: $NAMESPACE
  labels:
    app.kubernetes.io/name: vector-db-server
    app.kubernetes.io/part-of: local-models
type: Opaque
stringData:
  password: "$(random_password 32)"
MANIFEST
    echo "Secret $name created"
done
