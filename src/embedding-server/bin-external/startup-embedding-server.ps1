<#
.SYNOPSIS
    Starts the embedding-server pods (deployed by deploy-embedding-server.ps1) and waits until they are ready.

.DESCRIPTION
    Scales the deployment to 1 replica if it was stopped (0 replicas), then waits for the rollout
    (at most -TimeoutSeconds).
    Then runs smoke-test-embedding-server.ps1 (exits with code 1 if it fails).
    Docs: docs/dev/embedding-server/embedding-server-en-GB.md

.EXAMPLE
    .\startup-embedding-server.ps1
#>
param(
    [string]$Namespace = "local-models",
    [int]$TimeoutSeconds = 600
)

$ErrorActionPreference = "Stop"
$workload = "deployment/embedding-server"

function Invoke-Native {
    param([string]$Command, [string[]]$Arguments)
    # Native tools write progress to stderr: with "Stop", Windows PowerShell 5.1 would treat it as an error.
    $ErrorActionPreference = "Continue"
    & $Command $Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Command $($Arguments -join ' ') failed (exit code $LASTEXITCODE)" }
}

$ErrorActionPreference = "Continue"
$replicas = kubectl -n $Namespace get $workload -o "jsonpath={.spec.replicas}" 2> $null
$found = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = "Stop"
if (-not $found) { throw "$workload is not deployed in the namespace ${Namespace}: run deploy-embedding-server.ps1 first" }
if ("$replicas" -eq "0") {
    Invoke-Native kubectl -Arguments "-n", $Namespace, "scale", $workload, "--replicas=1"
}
Invoke-Native kubectl -Arguments "-n", $Namespace, "rollout", "status", $workload, "--timeout=${TimeoutSeconds}s"
& (Join-Path $PSScriptRoot "smoke-test-embedding-server.ps1") -Namespace $Namespace
if ($LASTEXITCODE -ne 0) { exit 1 }
Write-Host "embedding-server ready: ClusterIP only (port 8080), reached by the mcp-server."
