<#
.SYNOPSIS
    Smoke test of the llm-server and the embedding-server running in the cluster.

.DESCRIPTION
    Opens a kubectl port-forward to each service (both are ClusterIP only), then:
    - embedding-server: POST /v1/embeddings must return one vector of 1024 values;
    - llm-server: GET /v1/models must list the served model.
    Each server is checked on its own (a failure does not skip the other check); the
    port-forwards are always stopped. Exits with code 1 if a check fails.

.EXAMPLE
    .\src\bin\smoke-test-models.ps1
#>
param(
    [string]$Namespace = "local-models",
    [int]$EmbeddingLocalPort = 18080,
    [int]$LlmLocalPort = 18987,
    [int]$ExpectedDimensions = 1024,
    [string]$ExpectedModel = "Qwen/Qwen3-14B-AWQ"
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

$llmOk = Test-Server -Service "llm-server" -LocalPort $LlmLocalPort -RemotePort 8000 -Check {
    param($baseUrl)
    $models = Invoke-RestMethod -Uri "$baseUrl/v1/models"
    $ids = @($models.data | ForEach-Object { $_.id })
    if ($ids -contains $ExpectedModel) {
        Write-Host "OK   llm-server: /v1/models lists $ExpectedModel"
        return $true
    }
    Write-Host "FAIL llm-server: /v1/models lists '$($ids -join ', ')' (expected $ExpectedModel)"
    return $false
}

if (-not ($embeddingOk -and $llmOk)) { exit 1 }
Write-Host "Smoke test passed"
