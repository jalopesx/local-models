<#
.SYNOPSIS
    Creates the Kubernetes Secrets of the auth-server (Keycloak).

.DESCRIPTION
    - auth-server-web-client (key "secret"): client secret of the web-server OIDC client.
    - auth-server-first-admin (keys "username" and "password"): the first administrator of the
      local-models realm. The password is temporary: Keycloak asks for a new one at the first sign-in.
    Values are random, sent to kubectl through standard input and never printed. Existing Secrets
    are never changed: the realm is imported (and reads them) only on Keycloak's first start.
    The temporary password always satisfies the realm password policy (12+ characters, upper case,
    lower case and digits); otherwise Keycloak would refuse to import the realm and stop.

.EXAMPLE
    .\src\bin\create-auth-server-secrets.ps1
    .\src\bin\create-auth-server-secrets.ps1 -AdminUsername jalop
#>
param(
    [string]$Namespace = "local-models",
    [string]$AdminUsername = "admin"
)

$ErrorActionPreference = "Stop"
# 64 symbols: every random byte maps to one symbol without bias (byte % 64).
$alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_".ToCharArray()

function New-RandomPassword {
    param([int]$Length = 24)
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        while ($true) {
            $bytes = New-Object byte[] $Length
            $rng.GetBytes($bytes)
            $password = -join ($bytes | ForEach-Object { $alphabet[$_ % $alphabet.Length] })
            # -cmatch: case-sensitive. Retry until the password policy is satisfied.
            if ($password -cmatch "[A-Z]" -and $password -cmatch "[a-z]" -and $password -match "[0-9]") {
                return $password
            }
        }
    } finally {
        $rng.Dispose()
    }
}

function New-Secret {
    param([string]$Name, [hashtable]$Values)
    if (kubectl -n $Namespace get secret $Name --ignore-not-found -o name) {
        Write-Host "Secret $Name already exists: not changed"
        return
    }
    $data = ($Values.GetEnumerator() | Sort-Object Name | ForEach-Object {
        "  $($_.Name): " + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($_.Value))
    }) -join "`n"
    $manifest = @"
apiVersion: v1
kind: Secret
metadata:
  name: $Name
  namespace: $Namespace
  labels:
    app.kubernetes.io/name: auth-server
    app.kubernetes.io/part-of: local-models
type: Opaque
data:
$data
"@
    $manifest | kubectl apply -f - | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not create the Secret $Name" }
    Write-Host "Secret $Name created"
}

if ($AdminUsername -notmatch "^[a-z0-9._-]{3,64}$") {
    throw "AdminUsername must have 3 to 64 lower-case letters, digits, '.', '_' or '-'"
}

# --ignore-not-found: a missing object prints nothing instead of an error on stderr.
if (-not (kubectl get namespace $Namespace --ignore-not-found -o name)) {
    kubectl create namespace $Namespace | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not create the namespace $Namespace" }
}

New-Secret -Name "auth-server-web-client" -Values @{ secret = (New-RandomPassword -Length 32) }
New-Secret -Name "auth-server-first-admin" -Values @{ username = $AdminUsername; password = (New-RandomPassword) }

Write-Host ""
Write-Host "First administrator: user name '$AdminUsername' (if the Secret was created now)."
Write-Host "Show the temporary password (only you should see it):"
Write-Host "  [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl -n $Namespace get secret auth-server-first-admin -o jsonpath='{.data.password}')))"
