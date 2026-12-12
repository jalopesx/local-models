#!/usr/bin/env bash
# Builds the llm-server: pulls the external image (vLLM) into Docker Desktop.
# Runs the Maven build of this folder only (mvn -pl src/llm-server -am package -Pimage), from any folder.
# Output: target/llm-server (deployment files, scripts and llm-server-location.md).
# Docs: docs/dev/llm-server/llm-server-en-GB.md
# Usage: src/llm-server/build-llm-server.sh [extra Maven arguments, for example -DskipTests]
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
mvn -f "$REPO/pom.xml" -pl "src/llm-server" -am -Pimage package "$@"
echo "Done: $REPO/target/llm-server"
