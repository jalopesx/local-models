<#
.SYNOPSIS
    Deploys the embedding-server to Kubernetes from this folder (target/embedding-server).

.DESCRIPTION
    - The model files must be in the host cache first (preload-embedding-server: needs the internet once).
    - Checks that the image @embedding-server.image@ is in Docker Desktop (src/embedding-server/build-embedding-server.ps1 pulls it),
      or, with -Registry, tags it and pushes it to that registry (for a cluster that is not Docker Desktop).
    - Installs or upgrades the Helm chart (helm/, the default) or applies the raw manifests (k8s/, -Mode k8s).
      Never mix both modes on one cluster: they create the same objects.
    The pods start with the deployment; startup-embedding-server.ps1 waits until they are ready.
    Docs: docs/dev/embedding-server/embedding-server-en-GB.md

.EXAMPLE
    .\deploy-embedding-server.ps1
    .\deploy-embedding-server.ps1 -Mode k8s
    .\deploy-embedding-server.ps1 -Registry registry.example.local:5000
#>
param(
    [ValidateSet("helm", "k8s")]
    [string]$Mode = "helm",
    [string]$Registry = "",
    [string]$Namespace = "local-models"
)

$ErrorActionPreference = "Stop"
$name = "embedding-server"
$image = "@embedding-server.image@"
$repository = "@embedding-server.image.repository@"
$tag = "@embedding-server.image.tag@"

function Invoke-Native {
    param([string]$Command, [string[]]$Arguments)
    # Native tools write progress to stderr: with "Stop", Windows PowerShell 5.1 would treat it as an error.
    $ErrorActionPreference = "Continue"
    & $Command $Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Command $($Arguments -join ' ') failed (exit code $LASTEXITCODE)" }
}

function Test-Native {
    param([string]$Command, [string[]]$Arguments)
    $ErrorActionPreference = "Continue"
    & $Command $Arguments *> $null
    return ($LASTEXITCODE -eq 0)
}

$tools = "kubectl", "docker"
if ($Mode -eq "helm") { $tools += "helm" }
foreach ($tool in $tools) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "$tool is not installed or not on the PATH" }
}

if (-not (Test-Native kubectl -Arguments "get", "namespace", $Namespace)) {
    Invoke-Native kubectl -Arguments "create", "namespace", $Namespace
}

if (-not (Test-Native docker -Arguments "image", "inspect", $image)) {
    throw "The image $image is not in Docker Desktop: run src/$name/build-$name.ps1 first"
}
$deployedRepository = $repository
if ($Registry) {
    $deployedRepository = "$($Registry.TrimEnd('/'))/$repository"
    Invoke-Native docker -Arguments "tag", $image, "${deployedRepository}:$tag"
    Invoke-Native docker -Arguments "push", "${deployedRepository}:$tag"
}

if ($Mode -eq "helm") {
    $arguments = "upgrade", "--install", $name, (Join-Path $PSScriptRoot "helm"), "-n", $Namespace
    if ($Registry) { $arguments += "--set", "image.repository=$deployedRepository" }
    Invoke-Native helm -Arguments $arguments
} else {
    $kustomization = Join-Path $PSScriptRoot "k8s"
    if ($Registry) {
        # Overlay that only changes the image name (kustomize "images"); the manifests are not changed.
        $kustomization = Join-Path $PSScriptRoot "k8s-registry"
        New-Item -ItemType Directory -Force -Path $kustomization | Out-Null
        $overlay = "apiVersion: kustomize.config.k8s.io/v1beta1`nkind: Kustomization`nresources:`n  - ../k8s`nimages:`n  - name: $repository`n    newName: $deployedRepository`n"
        [IO.File]::WriteAllText((Join-Path $kustomization "kustomization.yaml"), $overlay)
    }
    Invoke-Native kubectl -Arguments "apply", "-k", $kustomization
}

Invoke-Native kubectl -Arguments "-n", $Namespace, "get", "pods,svc", "-l", "app.kubernetes.io/name=$name"
Write-Host "$name deployed ($Mode). Next: startup-$name.ps1"
