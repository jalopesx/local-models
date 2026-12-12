<#
.SYNOPSIS
    Builds the mcp-server: builds the mcp-server image into Docker Desktop.

.DESCRIPTION
    Runs the Maven build of this folder only (mvn -pl src/mcp-server -am package -Pimage), from any folder.
    Output: target/mcp-server (deployment files, scripts and mcp-server-location.md).
    Docs: docs/dev/mcp-server/mcp-server-en-GB.md

.EXAMPLE
    .\src\mcp-server\build-mcp-server.ps1
    .\src\mcp-server\build-mcp-server.ps1 -DskipTests
#>
$ErrorActionPreference = "Stop"
$repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
# Extra arguments ($args) go to Maven, for example -DskipTests.
# Maven and Docker write progress to stderr: with "Stop", Windows PowerShell 5.1 would treat it as an error.
$ErrorActionPreference = "Continue"
& mvn -f (Join-Path $repo "pom.xml") -pl "src/mcp-server" -am -Pimage package $args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Done: $(Join-Path $repo 'target\mcp-server')"
