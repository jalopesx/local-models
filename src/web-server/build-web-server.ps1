<#
.SYNOPSIS
    Builds the web-server: compiles and tests the jar and the front end, then builds the image into Docker Desktop.

.DESCRIPTION
    Runs the Maven build of this folder only (mvn -pl src/web-server -am package -Pimage), from any folder.
    Output: target/web-server (web-server.jar, deployment files, scripts and web-server-location.md).
    Docs: docs/dev/web-server/web-server-en-GB.md

.EXAMPLE
    .\src\web-server\build-web-server.ps1
    .\src\web-server\build-web-server.ps1 -DskipTests
#>
$ErrorActionPreference = "Stop"
$repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
# Extra arguments ($args) go to Maven, for example -DskipTests.
# Maven and Docker write progress to stderr: with "Stop", Windows PowerShell 5.1 would treat it as an error.
$ErrorActionPreference = "Continue"
& mvn -f (Join-Path $repo "pom.xml") -pl "src/web-server" -am -Pimage package $args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Done: $(Join-Path $repo 'target\web-server')"
