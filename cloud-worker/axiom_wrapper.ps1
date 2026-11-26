<#
.SYNOPSIS
    PowerShell 7 Orchestration Wrapper for Magnet AXIOM 10 (AxiomProcess.exe) on Worker Node.
.DESCRIPTION
    Supports staged processing (TRIAGE_FAST / DEEP_FULL), Cloud Evidence Acquisition flags
    (Google Workspace/Takeout/SWR, M365, iCloud, AI artifacts), and seamless checkpoint resume.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$CaseId,
    [Parameter(Mandatory = $true)]
    [string]$EvidencePath,
    [Parameter(Mandatory = $true)]
    [string]$ExpectedSha256,
    [ValidateSet("TRIAGE_FAST", "DEEP_FULL")]
    [string]$ProcessingProfile = "TRIAGE_FAST",
    [string]$CasesRoot = "E:\AXIOM_Cases",
    [string]$TempRoot = "D:\AXIOM_Temp",
    [switch]$IncludeCloudAcquisitions,
    [ValidateSet("DRY_RUN", "LIVE")]
    [string]$ExecutionMode = "DRY_RUN"
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "[AXIOM-Wrapper] Case=$CaseId | Profile=$ProcessingProfile | Mode=$ExecutionMode" -ForegroundColor Cyan

# Step 1: Pre-launch Read-Only SHA-256 Verification
& python (Join-Path $ScriptDir "hash_verifier.py") `
    --file $EvidencePath `
    --expected-sha256 $ExpectedSha256

if ($LASTEXITCODE -ne 0) {
    throw "Cryptographic SHA-256 verification failed on worker node! Aborting AXIOM launch."
}

if ($IncludeCloudAcquisitions) {
    Write-Host "[AXIOM-Wrapper] Cloud-to-Cloud acquisition enabled (Google Workspace/Takeout/SWR, M365, iCloud, AI artifacts) via worker backbone." -ForegroundColor Magenta
}

# Step 2: Execute Staged Checkpointable Runner
& python (Join-Path $ScriptDir "axiom_runner.py") `
    --case-id $CaseId `
    --evidence $EvidencePath `
    --expected-sha256 $ExpectedSha256 `
    --cases-root $CasesRoot `
    --temp-root $TempRoot `
    --profile $ProcessingProfile `
    --mode $ExecutionMode

$code = $LASTEXITCODE
if ($code -eq 75) {
    Write-Warning "[AXIOM-Wrapper] Case paused cleanly by Quota Guard (exit 75). resume_state.json preserved on $CasesRoot."
} elseif ($code -eq 0) {
    Write-Host "[AXIOM-Wrapper] Case $CaseId completed cleanly." -ForegroundColor Green
} else {
    throw "AXIOM Runner exited with unexpected error code $code"
}
exit $code
