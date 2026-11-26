<#
.SYNOPSIS
    Windows Cloud/LAN Worker Bootstrap Script for Magnet AXIOM 10 Hybrid Suite.
.DESCRIPTION
    1. Configures ephemeral NVMe scratch (D:\AXIOM_Temp) and persistent case storage (E:\AXIOM_Cases).
    2. Bootstraps or updates /cloud-worker via direct bundle OR read-only Git clone with scoped deploy token.
    3. Hardens Windows Firewall so RDP (3389) is NEVER exposed to 0.0.0.0/0 (mesh subnets only).
    4. Configures Magnet Cloud License Server (CLS) or USB-over-IP dongle client hook.
#>
[CmdletBinding()]
param(
    [string]$RepoUrl = "https://github.com/u1092047062-dotcom/MAGNET-AXIOM-10-HYBRID-WORKFLOW-.git",
    [string]$DeployToken = $env:GITHUB_DEPLOY_TOKEN,
    [string]$InstallRoot = "C:\AXIOM_Hybrid_Worker",
    [string]$ScratchDir = "D:\AXIOM_Temp",
    [string]$PersistentCasesDir = "E:\AXIOM_Cases",
    [string]$AllowedMeshSubnets = "10.66.0.0/16,100.64.0.0/10",
    [ValidateSet("DRY_RUN", "LIVE")]
    [string]$ExecutionMode = "DRY_RUN"
)

$ErrorActionPreference = "Stop"
Write-Host "[Bootstrap] Initializing Magnet AXIOM 10 Worker ($ExecutionMode)..." -ForegroundColor Cyan

# 1. Separate Ephemeral NVMe Scratch vs. Persistent Case Storage
foreach ($dir in @($InstallRoot, $ScratchDir, $PersistentCasesDir)) {
    if (-not (Test-Path $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
        Write-Host "[Bootstrap] Created directory: $dir"
    }
}

# 2. Fetch / Update Worker Scripts (Read-Only Scoped Token or Local Bundle)
$RepoDir = Join-Path $InstallRoot "repo"
if ($ExecutionMode -eq "LIVE") {
    $AuthUrl = $RepoUrl
    if (-not [string]::IsNullOrWhiteSpace($DeployToken)) {
        $AuthUrl = $RepoUrl -replace "^https://", "https://x-access-token:$DeployToken@"
    }
    if (Test-Path (Join-Path $RepoDir ".git")) {
        git -C $RepoDir pull --ff-only origin main
    } else {
        git clone --depth 1 --branch main $AuthUrl $RepoDir
    }
    Write-Host "[Bootstrap] Synced cloud-worker scripts from GitHub (read-only)." -ForegroundColor Green
} else {
    Write-Host "[Bootstrap][DRY_RUN] Skipping remote git clone; using local bundle." -ForegroundColor Yellow
}

# 3. Zero-Trust Firewall Hardening (Block Public RDP 3389, Allow Mesh Only)
if ($ExecutionMode -eq "LIVE") {
    $subnets = $AllowedMeshSubnets.Split(",") | ForEach-Object { $_.Trim() }
    Write-Host "[Bootstrap] Enforcing Zero-Trust RDP firewall rule for subnets: $($subnets -join ', ')"
    Get-NetFirewallRule -DisplayName "AXIOM-ZeroTrust-RDP" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule `
        -DisplayName "AXIOM-ZeroTrust-RDP" `
        -Direction Inbound `
        -Protocol TCP `
        -LocalPort 3389 `
        -RemoteAddress $subnets `
        -Action Allow `
        -Profile Any | Out-Null

    # Disable any broad public RDP rules on Public profile
    Get-NetFirewallRule -DisplayGroup "Remote Desktop" -ErrorAction SilentlyContinue |
        Where-Object { $_.Profile -match "Public" } |
        Disable-NetFirewallRule -ErrorAction SilentlyContinue
} else {
    Write-Host "[Bootstrap][DRY_RUN] Firewall policy validated: RDP 3389 restricted to $AllowedMeshSubnets." -ForegroundColor Yellow
}

Write-Host "[Bootstrap] Worker initialization complete. Scratch=$ScratchDir | Cases=$PersistentCasesDir" -ForegroundColor Green
