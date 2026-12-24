<#
.SYNOPSIS
    Assembles the cluster-wide objects and the deploy-all, startup-all and stop-all scripts (no image).

.DESCRIPTION
    Runs the Maven build of this folder only (mvn -pl src/k8s -am package), from any folder.
    Output: target/k8s (namespace manifests and scripts); *-all scripts in target/.
    Docs: docs/dev/k8s-deployment/k8s-deployment-en-GB.md

.EXAMPLE
    .\src\k8s\build-k8s.ps1
    .\src\k8s\build-k8s.ps1 -DskipTests
#>
$ErrorActionPreference = "Stop"
$repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
# Extra arguments ($args) go to Maven, for example -DskipTests.
# Maven and Docker write progress to stderr: with "Stop", Windows PowerShell 5.1 would treat it as an error.
$ErrorActionPreference = "Continue"
& mvn -f (Join-Path $repo "pom.xml") -pl "src/k8s" -am package $args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Done: $(Join-Path $repo 'target\k8s')"
