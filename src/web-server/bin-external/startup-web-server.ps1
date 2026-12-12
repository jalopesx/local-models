<#
.SYNOPSIS
    Starts the web-server pods (deployed by deploy-web-server.ps1) and waits until they are ready.

.DESCRIPTION
    Scales the deployment to 1 replica if it was stopped (0 replicas), then waits for the rollout
    (at most -TimeoutSeconds).
    Docs: docs/dev/web-server/web-server-en-GB.md

.EXAMPLE
    .\startup-web-server.ps1
#>
param(
    [string]$Namespace = "local-models",
    [int]$TimeoutSeconds = 600
)

$ErrorActionPreference = "Stop"
$workload = "deployment/web-server"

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
if (-not $found) { throw "$workload is not deployed in the namespace ${Namespace}: run deploy-web-server.ps1 first" }
if ("$replicas" -eq "0") {
    Invoke-Native kubectl -Arguments "-n", $Namespace, "scale", $workload, "--replicas=1"
}
Invoke-Native kubectl -Arguments "-n", $Namespace, "rollout", "status", $workload, "--timeout=${TimeoutSeconds}s"

Write-Host "web-server ready: http://localhost:8080"
