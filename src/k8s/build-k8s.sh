#!/usr/bin/env bash
# Assembles the cluster-wide objects and the deploy-all, startup-all and stop-all scripts (no image).
# Runs the Maven build of this folder only (mvn -pl src/k8s -am package), from any folder.
# Output: target/k8s (namespace manifests and scripts); *-all scripts in target/.
# Docs: docs/dev/k8s-deployment/k8s-deployment-en-GB.md
# Usage: src/k8s/build-k8s.sh [extra Maven arguments, for example -DskipTests]
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
mvn -f "$REPO/pom.xml" -pl "src/k8s" -am package "$@"
echo "Done: $REPO/target/k8s"
