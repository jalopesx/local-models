<#
.SYNOPSIS
    Builds the auth-server: builds the auth-server image (Keycloak) into Docker Desktop.

.DESCRIPTION
    Runs the Maven build of this folder only (mvn -pl src/auth-server -am package -Pimage), from any folder.
    Output: target/auth-server (deployment files, scripts and auth-server-location.md).
    Docs: docs/dev/auth-server/auth-server-en-GB.md

.EXAMPLE
    .\src\auth-server\build-auth-server.ps1
    .\src\auth-server\build-auth-server.ps1 -DskipTests
#>
$ErrorActionPreference = "Stop"
$repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
# Extra arguments ($args) go to Maven, for example -DskipTests.
# Maven and Docker write progress to stderr: with "Stop", Windows PowerShell 5.1 would treat it as an error.
$ErrorActionPreference = "Continue"
& mvn -f (Join-Path $repo "pom.xml") -pl "src/auth-server" -am -Pimage package $args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Done: $(Join-Path $repo 'target\auth-server')"
