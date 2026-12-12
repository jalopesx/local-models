<#
.SYNOPSIS
    Smoke test of the embedding-server running in the cluster.

.DESCRIPTION
    Opens a kubectl port-forward to the service (ClusterIP only), then:
    - POST /v1/embeddings must return one vector of 1024 values.
    The port-forward is always stopped. Exits with code 1 if the check fails.
    Run by startup-embedding-server.ps1.

.EXAMPLE
    .\smoke-test-embedding-server.ps1
#>
param(
    [string]$Namespace = "local-models",
    [int]$EmbeddingLocalPort = 18080,
    [int]$ExpectedDimensions = 1024
)

$ErrorActionPreference = "Stop"

function Start-PortForward {
    param([string]$Service, [int]$LocalPort, [int]$RemotePort)
    $process = Start-Process kubectl -ArgumentList "-n", $Namespace, "port-forward", "svc/$Service", "${LocalPort}:${RemotePort}" -PassThru -WindowStyle Hidden
    $deadline = (Get-Date).AddSeconds(20)
    while ((Get-Date) -lt $deadline) {
        $client = New-Object System.Net.Sockets.TcpClient
        try {
            $client.Connect("127.0.0.1", $LocalPort)
            return $process
        } catch {
            Start-Sleep -Milliseconds 500
        } finally {
            $client.Dispose()
        }
    }
    Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
    throw "port-forward to svc/$Service did not open local port $LocalPort"
}

function Test-Server {
    param([string]$Service, [int]$LocalPort, [int]$RemotePort, [scriptblock]$Check)
    $forward = $null
    try {
        $forward = Start-PortForward -Service $Service -LocalPort $LocalPort -RemotePort $RemotePort
        return (& $Check "http://127.0.0.1:$LocalPort")
    } catch {
        Write-Host "FAIL ${Service}: $($_.Exception.Message)"
        return $false
    } finally {
        if ($forward) { Stop-Process -Id $forward.Id -Force -ErrorAction SilentlyContinue }
    }
}

$embeddingOk = Test-Server -Service "embedding-server" -LocalPort $EmbeddingLocalPort -RemotePort 8080 -Check {
    param($baseUrl)
    $body = '{"input": "A base de conhecimento corre localmente."}'
    $embedding = Invoke-RestMethod -Method Post -Uri "$baseUrl/v1/embeddings" -ContentType "application/json" -Body $body
    $dimensions = $embedding.data[0].embedding.Count
    if ($dimensions -eq $ExpectedDimensions) {
        Write-Host "OK   embedding-server: /v1/embeddings returned $dimensions values"
        return $true
    }
    Write-Host "FAIL embedding-server: /v1/embeddings returned $dimensions values (expected $ExpectedDimensions)"
    return $false
}

if (-not $embeddingOk) { exit 1 }
Write-Host "Smoke test of the embedding-server passed"
