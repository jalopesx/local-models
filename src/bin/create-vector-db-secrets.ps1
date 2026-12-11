<#
.SYNOPSIS
    Creates the Kubernetes Secrets with the vector-db-server passwords (one per database user).

.DESCRIPTION
    For each user (postgres, mcp, webapp, keycloak, backup, restore) creates the Secret
    "vector-db-<user>" with a random password in the key "password", in the local-models namespace.
    Existing Secrets are never changed: the database reads the passwords only on its first start.
    Passwords are generated here, sent to kubectl through standard input and never printed.

.EXAMPLE
    .\src\bin\create-vector-db-secrets.ps1
#>
param(
    [string]$Namespace = "local-models"
)

$ErrorActionPreference = "Stop"
$users = @("postgres", "mcp", "webapp", "keycloak", "backup", "restore")
# 64 symbols: every random byte maps to one symbol without bias (byte % 64).
$alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_".ToCharArray()

function New-RandomPassword {
    param([int]$Length = 32)
    $bytes = New-Object byte[] $Length
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    -join ($bytes | ForEach-Object { $alphabet[$_ % $alphabet.Length] })
}

# --ignore-not-found: a missing object prints nothing instead of an error on stderr.
if (-not (kubectl get namespace $Namespace --ignore-not-found -o name)) {
    kubectl create namespace $Namespace | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not create the namespace $Namespace" }
}

foreach ($user in $users) {
    $name = "vector-db-$user"
    if (kubectl -n $Namespace get secret $name --ignore-not-found -o name) {
        Write-Host "Secret $name already exists: not changed"
        continue
    }
    $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((New-RandomPassword)))
    $manifest = @"
apiVersion: v1
kind: Secret
metadata:
  name: $name
  namespace: $Namespace
  labels:
    app.kubernetes.io/name: vector-db-server
    app.kubernetes.io/part-of: local-models
type: Opaque
data:
  password: $encoded
"@
    $manifest | kubectl apply -f - | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not create the Secret $name" }
    Write-Host "Secret $name created"
}
