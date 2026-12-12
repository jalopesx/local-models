#!/usr/bin/env bash
# Builds the web-server: compiles and tests the jar and the front end, then builds the image into Docker Desktop.
# Runs the Maven build of this folder only (mvn -pl src/web-server -am package -Pimage), from any folder.
# Output: target/web-server (web-server.jar, deployment files, scripts and web-server-location.md).
# Docs: docs/dev/web-server/web-server-en-GB.md
# Usage: src/web-server/build-web-server.sh [extra Maven arguments, for example -DskipTests]
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
mvn -f "$REPO/pom.xml" -pl "src/web-server" -am -Pimage package "$@"
echo "Done: $REPO/target/web-server"
