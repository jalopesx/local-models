<#
.SYNOPSIS
    Stops all six services in reverse startup order, keeping the database volume and Secrets.
.DESCRIPTION
    Scales each workload to zero and waits for its pods to terminate before stopping the next one.
    Docs: docs/dev/k8s-deployment/k8s-deployment-en-GB.md
.EXAMPLE
    .\stop-all.ps1 -Namespace local-models
#>
param(
    [ValidateNotNullOrEmpty()]
    [string]$Namespace = "local-models"
)

$ErrorActionPreference = "Stop"
foreach ($workload in "deployment/web-server", "deployment/mcp-server", "deployment/llm-server",
                      "deployment/embedding-server", "deployment/auth-server", "statefulset/vector-db-server") {
    $name = $workload.Split("/")[1]
    Write-Host "Stopping $name..."
    kubectl -n $Namespace scale $workload --replicas=0
    if ($LASTEXITCODE -ne 0) { throw "Failed to scale $workload to zero." }

    kubectl -n $Namespace wait --for=delete pods -l "app.kubernetes.io/name=$name" --timeout=600s
    if ($LASTEXITCODE -ne 0) { throw "Failed to confirm that all $name pods terminated." }
}
Write-Host "All services stopped."
