<#
.SYNOPSIS
    Launch a RenderGrid AI worker agent on Windows using worker\.env.
#>
param(
    [string]$EnvFile = ""
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir

if ([string]::IsNullOrWhiteSpace($EnvFile)) {
    $EnvFile = Join-Path $ProjectRoot "worker\.env"
}

if (-not (Test-Path $EnvFile)) {
    Write-Error "Missing $EnvFile. Copy worker\.env.worker.example to worker\.env and configure MASTER_URL, WORKER_TOKEN, STORAGE_DIR, and BLENDER_PATH."
    exit 1
}

Set-Location $ProjectRoot
$VenvActivate = Join-Path $ProjectRoot ".venv\Scripts\Activate.ps1"
if (Test-Path $VenvActivate) {
    . $VenvActivate
}

python -m worker.worker_agent --env-file $EnvFile
