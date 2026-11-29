# NEXUS AI - start local backend on Windows (127.0.0.1:8765)
# API key is entered in this session only and is NOT written to disk or repo.
#
# Run from repo root:
#   powershell -ExecutionPolicy Bypass -File scripts\windows\start-backend.ps1
#
# Compatible with Windows PowerShell 5.1 and PowerShell 7+.
# File is ASCII-only to avoid PS 5.1 encoding parse failures.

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

# Build provider JSON without hand-written quote nesting (PS 5.1 safe).
# ConvertTo-Json + force array brackets for single-element PS 5.1 quirk.
function ConvertTo-NexusModelsJson {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$BaseUrl,
        [Parameter(Mandatory = $true)][string]$ApiKeyEnv,
        [Parameter(Mandatory = $true)][string]$Model
    )
    $entry = @{
        name            = $Name
        base_url        = $BaseUrl
        api_key_env     = $ApiKeyEnv
        model           = $Model
        free_tier_only  = $true
        timeout_seconds = 45
    }
    $json = ConvertTo-Json -InputObject @($entry) -Compress -Depth 6
    if ($json.Length -gt 0 -and $json[0] -ne '[') {
        $json = '[' + $json + ']'
    }
    return $json
}

if ($choice -eq "2") {
    $env:GROQ_API_KEY = $plainKey
    $env:NEXUS_FREE_MODELS = ConvertTo-NexusModelsJson -Name "groq-oss-20b" -BaseUrl "https://api.groq.com/openai/v1" -ApiKeyEnv "GROQ_API_KEY" -Model "openai/gpt-oss-20b"
    $env:NEXUS_JUDGE_PROVIDER = "groq-oss-20b"
    Write-Host "Provider: Groq (key only in this session; value not printed)." -ForegroundColor Green
}
else {
    $env:OPENROUTER_API_KEY = $plainKey
    $env:NEXUS_FREE_MODELS = ConvertTo-NexusModelsJson -Name "openrouter-free" -BaseUrl "https://openrouter.ai/api/v1" -ApiKeyEnv "OPENROUTER_API_KEY" -Model "openrouter/free"
    $env:NEXUS_JUDGE_PROVIDER = "openrouter-free"
    Write-Host "Provider: OpenRouter free (key only in this session; value not printed)." -ForegroundColor Green
}

# Drop plaintext copy ASAP (child process inherits env at start).
$plainKey = $null

Write-Host ""
Write-Host "Starting uvicorn. Leave this window open." -ForegroundColor Cyan
Write-Host "When you see: Uvicorn running on http://127.0.0.1:8765" -ForegroundColor Cyan
Write-Host "open a SECOND PowerShell window and run:" -ForegroundColor Cyan
Write-Host "  scripts\windows\run-personality-test.ps1" -ForegroundColor Cyan
Write-Host "Stop backend: Ctrl+C in this window." -ForegroundColor Yellow
Write-Host ""

$runLine = "{0} -m uvicorn backend.app:app --host 127.0.0.1 --port 8765" -f $pyCmd
& cmd.exe /c $runLine
