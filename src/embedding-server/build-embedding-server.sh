#!/usr/bin/env bash
# Builds the embedding-server: pulls the external image (Text Embeddings Inference) into Docker Desktop.
# Runs the Maven build of this folder only (mvn -pl src/embedding-server -am package -Pimage), from any folder.
# Output: target/embedding-server (deployment files, scripts and embedding-server-location.md).
# Docs: docs/dev/embedding-server/embedding-server-en-GB.md
# Usage: src/embedding-server/build-embedding-server.sh [extra Maven arguments, for example -DskipTests]
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
mvn -f "$REPO/pom.xml" -pl "src/embedding-server" -am -Pimage package "$@"
echo "Done: $REPO/target/embedding-server"
