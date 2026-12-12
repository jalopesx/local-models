#!/usr/bin/env bash
# Builds the mcp-server: builds the mcp-server image into Docker Desktop.
# Runs the Maven build of this folder only (mvn -pl src/mcp-server -am package -Pimage), from any folder.
# Output: target/mcp-server (deployment files, scripts and mcp-server-location.md).
# Docs: docs/dev/mcp-server/mcp-server-en-GB.md
# Usage: src/mcp-server/build-mcp-server.sh [extra Maven arguments, for example -DskipTests]
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
mvn -f "$REPO/pom.xml" -pl "src/mcp-server" -am -Pimage package "$@"
echo "Done: $REPO/target/mcp-server"
