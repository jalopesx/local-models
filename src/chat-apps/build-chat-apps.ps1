<#
.SYNOPSIS
    Builds the chat-apps: compiles and tests the console chat apps (no image).

.DESCRIPTION
    Runs the Maven build of this folder only (mvn -pl src/chat-apps -am package), from any folder.
    Output: target/chat-apps (chat-apps.jar and the Python chat app).
    Docs: docs/dev/chat-apps/chat-apps-en-GB.md

.EXAMPLE
    .\src\chat-apps\build-chat-apps.ps1
    .\src\chat-apps\build-chat-apps.ps1 -DskipTests
#>
$ErrorActionPreference = "Stop"
$repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
# Extra arguments ($args) go to Maven, for example -DskipTests.
# Maven and Docker write progress to stderr: with "Stop", Windows PowerShell 5.1 would treat it as an error.
$ErrorActionPreference = "Continue"
& mvn -f (Join-Path $repo "pom.xml") -pl "src/chat-apps" -am package $args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Done: $(Join-Path $repo 'target\chat-apps')"
