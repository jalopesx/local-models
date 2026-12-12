<#
.SYNOPSIS
    Builds the llm-server: pulls the external image (vLLM) into Docker Desktop.

.DESCRIPTION
    Runs the Maven build of this folder only (mvn -pl src/llm-server -am package -Pimage), from any folder.
    Output: target/llm-server (deployment files, scripts and llm-server-location.md).
    Docs: docs/dev/llm-server/llm-server-en-GB.md

.EXAMPLE
    .\src\llm-server\build-llm-server.ps1
    .\src\llm-server\build-llm-server.ps1 -DskipTests
#>
$ErrorActionPreference = "Stop"
$repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
# Extra arguments ($args) go to Maven, for example -DskipTests.
# Maven and Docker write progress to stderr: with "Stop", Windows PowerShell 5.1 would treat it as an error.
$ErrorActionPreference = "Continue"
& mvn -f (Join-Path $repo "pom.xml") -pl "src/llm-server" -am -Pimage package $args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Done: $(Join-Path $repo 'target\llm-server')"
