#!/usr/bin/env bash
# Builds the vector-db-server: pulls the external image (PostgreSQL + pgvector) into Docker Desktop.
# Runs the Maven build of this folder only (mvn -pl src/vector-db-server -am package -Pimage), from any folder.
# Output: target/vector-db-server (deployment files, scripts and vector-db-server-location.md).
# Docs: docs/dev/vector-db-server/vector-db-server-en-GB.md
# Usage: src/vector-db-server/build-vector-db-server.sh [extra Maven arguments, for example -DskipTests]
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
mvn -f "$REPO/pom.xml" -pl "src/vector-db-server" -am -Pimage package "$@"
echo "Done: $REPO/target/vector-db-server"
