<#
.SYNOPSIS
    Starts the llm-server pods (deployed by deploy-llm-server.ps1) and waits until they are ready.

.DESCRIPTION
    Scales the deployment to 1 replica if it was stopped (0 replicas), then waits for the rollout
    (at most -TimeoutSeconds).
    Then runs smoke-test-llm-server.ps1 (exits with code 1 if it fails).
    Docs: docs/dev/llm-server/llm-server-en-GB.md

.EXAMPLE
    .\startup-llm-server.ps1
#>
param(
    [string]$Namespace = "local-models",
    [int]$TimeoutSeconds = 1800
)

$ErrorActionPreference = "Stop"
$workload = "deployment/llm-server"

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
if (-not $found) { throw "$workload is not deployed in the namespace ${Namespace}: run deploy-llm-server.ps1 first" }
if ("$replicas" -eq "0") {
    Invoke-Native kubectl -Arguments "-n", $Namespace, "scale", $workload, "--replicas=1"
}
Invoke-Native kubectl -Arguments "-n", $Namespace, "rollout", "status", $workload, "--timeout=${TimeoutSeconds}s"
& (Join-Path $PSScriptRoot "smoke-test-llm-server.ps1") -Namespace $Namespace
if ($LASTEXITCODE -ne 0) { exit 1 }
Write-Host "llm-server ready: ClusterIP only (port 8000), reached by the web-server (kubectl port-forward for the console chat apps)."
