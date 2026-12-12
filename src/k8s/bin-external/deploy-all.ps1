<#
.SYNOPSIS
    Deploys every image, in order, from target/ (each image from its own folder target/<image-name>).

.DESCRIPTION
    Order: namespace (k8s), vector-db-server, auth-server, embedding-server, llm-server, mcp-server, web-server.
    Every image must be built first (src/<image-name>/build-<image-name>.ps1) and the model files preloaded
    (target/llm-server/preload-llm-server.ps1, target/embedding-server/preload-embedding-server.ps1).
    Docs: docs/dev/k8s-deployment/k8s-deployment-en-GB.md

.EXAMPLE
    .\deploy-all.ps1
    .\deploy-all.ps1 -Mode k8s
#>
param(
    [ValidateSet("helm", "k8s")]
    [string]$Mode = "helm",
    [string]$Registry = "",
    [string]$Namespace = "local-models",
    [string]$AdminUsername = "admin"
)

$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "k8s\deploy-k8s.ps1")
foreach ($name in "vector-db-server", "auth-server", "embedding-server", "llm-server", "mcp-server", "web-server") {
    $script = Join-Path $PSScriptRoot "$name\deploy-$name.ps1"
    if (-not (Test-Path $script)) { throw "$script not found: build the $name first (src\$name\build-$name.ps1)" }
    $options = @{ Mode = $Mode; Registry = $Registry; Namespace = $Namespace }
    if ($name -eq "auth-server") { $options.AdminUsername = $AdminUsername }
    & $script @options
}
Write-Host "All images deployed. Next: startup-all.ps1"
