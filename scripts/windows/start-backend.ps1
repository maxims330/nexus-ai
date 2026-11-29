# NEXUS AI - start local backend on Windows (127.0.0.1:8765)
# API key is entered in this session only and is NOT written to disk or repo.
#
# Run from repo root:
#   powershell -ExecutionPolicy Bypass -File scripts\windows\start-backend.ps1
#
# Compatible with Windows PowerShell 5.1 and PowerShell 7+.

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

. (Join-Path $PSScriptRoot "Resolve-NexusPython.ps1")

Write-Host ""
Write-Host "=== NEXUS: start local backend ===" -ForegroundColor Cyan
Write-Host "Address: http://127.0.0.1:8765  (this computer only)"
Write-Host "API key will NOT be saved to project files."
Write-Host ""

$pyCmd = Get-NexusPythonCommand
if (-not $pyCmd) {
    Write-NexusPythonRequirement
    exit 1
}

$ver = & cmd.exe /c "$pyCmd --version" 2>&1 | Out-String
Write-Host ("Python: {0} ({1})" -f $ver.Trim(), $pyCmd) -ForegroundColor Green

Write-Host "Installing dependencies from backend\requirements.txt (if needed)..."
& cmd.exe /c "$pyCmd -m pip install -r backend\requirements.txt"
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: pip install failed." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Choose free provider:" -ForegroundColor Cyan
Write-Host "  1) OpenRouter free  (default)"
Write-Host "  2) Groq free (openai/gpt-oss-20b)"
$choice = Read-Host "Number (1 or 2, Enter = 1)"
if ([string]::IsNullOrWhiteSpace($choice)) {
    $choice = "1"
}

Write-Host ""
Write-Host "Paste API key (input is hidden). Do not paste it into chat or files." -ForegroundColor Yellow
$secure = Read-Host "API key" -AsSecureString
if ($null -eq $secure -or $secure.Length -eq 0) {
    Write-Host "ERROR: Empty key - aborted." -ForegroundColor Red
    exit 1
}

$BSTR = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $plainKey = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($BSTR)
}
finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($BSTR)
}
if ($null -ne $secure) {
    $secure.Dispose()
}
$secure = $null

if ([string]::IsNullOrWhiteSpace($plainKey)) {
    Write-Host "ERROR: Empty key - aborted." -ForegroundColor Red
    exit 1
}

# Build NEXUS_FREE_MODELS as pure ASCII JSON (single-quoted literals).
# Avoids PS 5.1 parse failures from nested quotes / encoding issues.
# Must match nexus_core.engine.ProviderConfig allowlist.
if ($choice -eq "2") {
    $env:GROQ_API_KEY = $plainKey
    $env:NEXUS_FREE_MODELS = '[{