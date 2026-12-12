<#
.SYNOPSIS
    Starts every image, in order, and waits until each one is ready (vector-db-server, auth-server, embedding-server, llm-server, mcp-server, web-server).

.DESCRIPTION
    Runs target/<image-name>/startup-<image-name>.ps1 for every image; stops at the first one that fails.
    Docs: docs/dev/k8s-deployment/k8s-deployment-en-GB.md

.EXAMPLE
    .\startup-all.ps1
#>
param(
    [string]$Namespace = "local-models"
)

$ErrorActionPreference = "Stop"
foreach ($name in "vector-db-server", "auth-server", "embedding-server", "llm-server", "mcp-server", "web-server") {
    & (Join-Path $PSScriptRoot "$name\startup-$name.ps1") -Namespace $Namespace
    if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) { throw "startup-$name failed" }
}
Write-Host "All images started."
