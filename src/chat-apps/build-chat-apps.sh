#!/usr/bin/env bash
# Builds the chat-apps: compiles and tests the console chat apps (no image).
# Runs the Maven build of this folder only (mvn -pl src/chat-apps -am package), from any folder.
# Output: target/chat-apps (chat-apps.jar and the Python chat app).
# Docs: docs/dev/chat-apps/chat-apps-en-GB.md
# Usage: src/chat-apps/build-chat-apps.sh [extra Maven arguments, for example -DskipTests]
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
mvn -f "$REPO/pom.xml" -pl "src/chat-apps" -am package "$@"
echo "Done: $REPO/target/chat-apps"
