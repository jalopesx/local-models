#!/usr/bin/env bash
# Builds the auth-server: builds the auth-server image (Keycloak) into Docker Desktop.
# Runs the Maven build of this folder only (mvn -pl src/auth-server -am package -Pimage), from any folder.
# Output: target/auth-server (deployment files, scripts and auth-server-location.md).
# Docs: docs/dev/auth-server/auth-server-en-GB.md
# Usage: src/auth-server/build-auth-server.sh [extra Maven arguments, for example -DskipTests]
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
mvn -f "$REPO/pom.xml" -pl "src/auth-server" -am -Pimage package "$@"
echo "Done: $REPO/target/auth-server"
