<#
.SYNOPSIS
    Blocks inbound connections from the network to the ports that Docker Desktop publishes
    for the local-models services, so that they are reachable only from this PC.

.DESCRIPTION
    Docker Desktop publishes Kubernetes LoadBalancer services on all network interfaces
    (0.0.0.0), and its own Windows Firewall rule allows inbound connections on the Public
    profile. This script creates one Windows Firewall rule that blocks inbound TCP connections
    to the given ports on every profile. Block rules take precedence over allow rules.
    Connections from this PC (localhost) are loopback traffic, which the firewall does not
    filter, so the browser on the PC keeps working.

    Default ports: 8180 (auth-server) and 8080 (web-server).
    Running it again replaces the rule. Remove it with -Remove.
    Needs an elevated PowerShell ("Run as administrator").

.EXAMPLE
    .\src\bin\block-published-ports.ps1
    .\src\bin\block-published-ports.ps1 -Remove
#>
#Requires -RunAsAdministrator
param(
    [int[]]$Ports = @(8180, 8080),
    [switch]$Remove
)

$ErrorActionPreference = "Stop"
$ruleName = "local-models: block inbound to published ports"

Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
if ($Remove) {
    Write-Host "Rule '$ruleName' removed"
    return
}

New-NetFirewallRule -DisplayName $ruleName `
    -Description "Docker Desktop publishes these local-models ports on all interfaces; only this PC may use them." `
    -Direction Inbound -Action Block -Protocol TCP -LocalPort $Ports -Profile Any | Out-Null

Write-Host "Rule '$ruleName' created: inbound TCP $($Ports -join ', ') blocked from the network (all profiles)"
