<#
.SYNOPSIS
    Builds the embedding-server: pulls the external image (Text Embeddings Inference) into Docker Desktop.

.DESCRIPTION
    Runs the Maven build of this folder only (mvn -pl src/embedding-server -am package -Pimage), from any folder.
    Output: target/embedding-server (deployment files, scripts and embedding-server-location.md).
    Docs: docs/dev/embedding-server/embedding-server-en-GB.md

.EXAMPLE
    .\src\embedding-server\build-embedding-server.ps1
    .\src\embedding-server\build-embedding-server.ps1 -DskipTests
#>
$ErrorActionPreference = "Stop"
$repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
# Extra arguments ($args) go to Maven, for example -DskipTests.
# Maven and Docker write progress to stderr: with "Stop", Windows PowerShell 5.1 would treat it as an error.
$ErrorActionPreference = "Continue"
& mvn -f (Join-Path $repo "pom.xml") -pl "src/embedding-server" -am -Pimage package $args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Done: $(Join-Path $repo 'target\embedding-server')"
