<#
.SYNOPSIS
    Builds the vector-db-server: pulls the external image (PostgreSQL + pgvector) into Docker Desktop.

.DESCRIPTION
    Runs the Maven build of this folder only (mvn -pl src/vector-db-server -am package -Pimage), from any folder.
    Output: target/vector-db-server (deployment files, scripts and vector-db-server-location.md).
    Docs: docs/dev/vector-db-server/vector-db-server-en-GB.md

.EXAMPLE
    .\src\vector-db-server\build-vector-db-server.ps1
    .\src\vector-db-server\build-vector-db-server.ps1 -DskipTests
#>
$ErrorActionPreference = "Stop"
$repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
# Extra arguments ($args) go to Maven, for example -DskipTests.
# Maven and Docker write progress to stderr: with "Stop", Windows PowerShell 5.1 would treat it as an error.
$ErrorActionPreference = "Continue"
& mvn -f (Join-Path $repo "pom.xml") -pl "src/vector-db-server" -am -Pimage package $args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Done: $(Join-Path $repo 'target\vector-db-server')"
