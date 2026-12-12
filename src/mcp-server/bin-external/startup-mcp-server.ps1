<#
.SYNOPSIS
    Starts the mcp-server pods (deployed by deploy-mcp-server.ps1) and waits until they are ready.

.DESCRIPTION
    Scales the deployment to 1 replica if it was stopped (0 replicas), then waits for the rollout
    (at most -TimeoutSeconds).
    Docs: docs/dev/mcp-server/mcp-server-en-GB.md

.EXAMPLE
    .\startup-mcp-server.ps1
#>
param(
    [string]$Namespace = "local-models",
    [int]$TimeoutSeconds = 600
)

$ErrorActionPreference = "Stop"
$workload = "deployment/mcp-server"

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
if (-not $found) { throw "$workload is not deployed in the namespace ${Namespace}: run deploy-mcp-server.ps1 first" }
if ("$replicas" -eq "0") {
    Invoke-Native kubectl -Arguments "-n", $Namespace, "scale", $workload, "--replicas=1"
}
Invoke-Native kubectl -Arguments "-n", $Namespace, "rollout", "status", $workload, "--timeout=${TimeoutSeconds}s"

Write-Host "mcp-server ready: ClusterIP only (port 5000), reached by the web-server."
