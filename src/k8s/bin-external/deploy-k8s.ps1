<#
.SYNOPSIS
    Creates the cluster-wide objects of local-models from this folder (target/k8s): the namespace.

.DESCRIPTION
    The namespace has its own kustomization (k8s/namespace): "kubectl delete -k" on an image never deletes it
    (and the database volume and Secrets in it). On the development PC, also run block-published-ports.ps1 once,
    in an elevated PowerShell, so that the ports Docker Desktop publishes are reachable only from the PC.
    Docs: docs/dev/k8s-deployment/k8s-deployment-en-GB.md

.EXAMPLE
    .\deploy-k8s.ps1
#>
$ErrorActionPreference = "Continue"
kubectl apply -k (Join-Path $PSScriptRoot "k8s\namespace")
if ($LASTEXITCODE -ne 0) { throw "kubectl apply failed (exit code $LASTEXITCODE)" }
