#!/usr/bin/env bash
# Deploys the vector-db-server to Kubernetes from this folder (target/vector-db-server).
#   - Creates the database passwords (create-vector-db-secrets: existing Secrets are kept).
#   - Checks that the image @vector-db-server.image@ is in the local Docker engine (src/vector-db-server/build-vector-db-server.sh pulls it),
#     or, with --registry, tags it and pushes it to that registry (for a cluster that is not Docker Desktop).
#   - Installs or upgrades the Helm chart (helm/, the default) or applies the raw manifests (k8s/, --mode k8s).
#     Never mix both modes on one cluster: they create the same objects.
# The pods start with the deployment; startup-vector-db-server.sh waits until they are ready.
# Docs: docs/dev/vector-db-server/vector-db-server-en-GB.md
# Usage: ./deploy-vector-db-server.sh [--mode helm|k8s] [--registry HOST[:PORT]] [--namespace NAME]
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NAME="vector-db-server"
IMAGE="@vector-db-server.image@"
REPOSITORY="@vector-db-server.image.repository@"
TAG="@vector-db-server.image.tag@"
MODE="helm"
REGISTRY=""
NAMESPACE="local-models"

while [ $# -gt 0 ]; do
    case "$1" in
        --mode) MODE="$2"; shift 2 ;;
        --registry) REGISTRY="${2%/}"; shift 2 ;;
        --namespace) NAMESPACE="$2"; shift 2 ;;
        *) echo "Unknown argument: $1" >&2; exit 2 ;;
    esac
done
case "$MODE" in helm|k8s) ;; *) echo "--mode must be helm or k8s" >&2; exit 2 ;; esac

TOOLS="kubectl docker"
[ "$MODE" = "helm" ] && TOOLS="$TOOLS helm"
for tool in $TOOLS; do
    command -v "$tool" > /dev/null || { echo "$tool is not installed or not on the PATH" >&2; exit 1; }
done

kubectl get namespace "$NAMESPACE" > /dev/null 2>&1 || kubectl create namespace "$NAMESPACE"

bash "$HERE/create-vector-db-secrets.sh" --namespace "$NAMESPACE"

if ! docker image inspect "$IMAGE" > /dev/null 2>&1; then
    echo "The image $IMAGE is not in the local Docker engine: run src/$NAME/build-$NAME.sh first" >&2
    exit 1
fi
DEPLOYED_REPOSITORY="$REPOSITORY"
if [ -n "$REGISTRY" ]; then
    DEPLOYED_REPOSITORY="$REGISTRY/$REPOSITORY"
    docker tag "$IMAGE" "$DEPLOYED_REPOSITORY:$TAG"
    docker push "$DEPLOYED_REPOSITORY:$TAG"
fi

if [ "$MODE" = "helm" ]; then
    set -- upgrade --install "$NAME" "$HERE/helm" -n "$NAMESPACE"
    [ -n "$REGISTRY" ] && set -- "$@" --set "image.repository=$DEPLOYED_REPOSITORY"
    helm "$@"
else
    KUSTOMIZATION="$HERE/k8s"
    if [ -n "$REGISTRY" ]; then
        # Overlay that only changes the image name (kustomize "images"); the manifests are not changed.
        KUSTOMIZATION="$HERE/k8s-registry"
        mkdir -p "$KUSTOMIZATION"
        printf 'apiVersion: kustomize.config.k8s.io/v1beta1\nkind: Kustomization\nresources:\n  - ../k8s\nimages:\n  - name: %s\n    newName: %s\n' \
            "$REPOSITORY" "$DEPLOYED_REPOSITORY" > "$KUSTOMIZATION/kustomization.yaml"
    fi
    kubectl apply -k "$KUSTOMIZATION"
fi

kubectl -n "$NAMESPACE" get pods,svc -l "app.kubernetes.io/name=$NAME"
echo "$NAME deployed ($MODE). Next: startup-$NAME.sh"
