#!/usr/bin/env bash
# Creates the cluster-wide objects of local-models from this folder (target/k8s): the namespace.
# The namespace has its own kustomization (k8s/namespace): "kubectl delete -k" on an image never deletes it
# (and the database volume and Secrets in it). On a Windows development PC, also run block-published-ports.ps1.
# Docs: docs/dev/k8s-deployment/k8s-deployment-en-GB.md
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
kubectl apply -k "$HERE/k8s/namespace"
