# NEXUS AI - one-shot local diagnostics (PowerShell 5.1+)
# Starts backend, sends one /chat probe, shows provider_diagnostics.log, stops backend.
# Does NOT print API keys. Does NOT require a second PowerShell window.
#
# Usage (from project root):
#   powershell -ExecutionPolicy Bypass -File scripts\windows\run-diagnostics-once.ps1

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

. (Join-Path $PSScriptRoot "Resolve-NexusPython.ps1")

$LogDir = Join-Path $RepoRoot "scripts\reports"
if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir | Out-Null
}
$DiagLog = Join-Path $LogDir "provider_diagnostics.log"
$UvicornOutLog = Join-Path $LogDir "uvicorn_stdout.log"
$UvicornErrLog = Join-Path $LogDir "uvicorn_stderr.log"
$env:NEXUS_DIAGNOSTICS_LOG = $DiagLog

Write-Host ""
Write-Host "=== NEXUS: one-shot diagnostics ===" -ForegroundColor Cyan
Write-Host "Project: $RepoRoot"
Write-Host "Diagnostics file: $DiagLog"
Write-Host ""

$pyCmd = Get-NexusPythonCommand
if (-not $pyCmd) {
    Write-NexusPythonRequirement
    exit 1
}

Write-Host "Installing deps if needed..."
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
if ([string]::IsNullOrWhiteSpace($choice)) { $choice = "1" }

Write-Host ""
Write-Host "Paste API key (hidden). Not saved to disk or printed." -ForegroundColor Yellow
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
if ($null -ne $secure) { $secure.Dispose() }
$secure = $null

if ([string]::IsNullOrWhiteSpace($plainKey)) {
    Write-Host "ERROR: Empty key - aborted." -ForegroundColor Red
    exit 1
}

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
    Write-Host "Provider: Groq (session only)." -ForegroundColor Green
}
else {
    $env:OPENROUTER_API_KEY = $plainKey
    $env:NEXUS_FREE_MODELS = ConvertTo-NexusModelsJson -Name "openrouter-free" -BaseUrl "https://openrouter.ai/api/v1" -ApiKeyEnv "OPENROUTER_API_KEY" -Model "openrouter/free"
    $env:NEXUS_JUDGE_PROVIDER = "openrouter-free"
    Write-Host "Provider: OpenRouter free (session only)." -ForegroundColor Green
}
$plainKey = $null

# Clear previous diagnostic lines for this run marker
$marker = "=== NEXUS diagnostics run $(Get-Date -Format o) ==="
Add-Content -Path $DiagLog -Value $marker -Encoding UTF8

Write-Host "Starting uvicorn in background..." -ForegroundColor Cyan
if (Test-Path $UvicornOutLog) { Remove-Item $UvicornOutLog -Force }
if (Test-Path $UvicornErrLog) { Remove-Item $UvicornErrLog -Force }

$uvicornCmd = "$pyCmd -m uvicorn backend.app:app --host 127.0.0.1 --port 8765"
$proc = Start-Process -FilePath "cmd.exe" -ArgumentList "/c", $uvicornCmd -WorkingDirectory $RepoRoot -RedirectStandardOutput $UvicornOutLog -RedirectStandardError $UvicornErrLog -PassThru -WindowStyle Hidden

$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    try {
        $h = Invoke-WebRequest -Uri "http://127.0.0.1:8765/health" -UseBasicParsing -TimeoutSec 2
        if ($h.StatusCode -eq 200) {
            $ready = $true
            Write-Host "Backend ready (HTTP 200 /health)." -ForegroundColor Green
            break
        }
    } catch {
        # still starting
    }
}

if (-not $ready) {
    Write-Host "ERROR: Backend did not become ready on 127.0.0.1:8765" -ForegroundColor Red
    if (Test-Path $UvicornOutLog) {
        Write-Host "--- uvicorn stdout (tail) ---" -ForegroundColor Yellow
        Get-Content $UvicornOutLog -Tail 30
    }
    if (Test-Path $UvicornErrLog) {
        Write-Host "--- uvicorn stderr (tail) ---" -ForegroundColor Yellow
        Get-Content $UvicornErrLog -Tail 30
    }
    if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
    exit 1
}

Write-Host "Sending one /chat probe (expect success OR 502 with file log)..." -ForegroundColor Cyan
$probeBody = '{"message":"Diagnostyka NEXUS - jedno krotkie pytanie testowe","history":[],"memory":[],"assistant_name":"NEXUS","personality":"Przyjazny i konkretny","custom_instructions":""}'
try {
    $chat = Invoke-WebRequest -Uri "http://127.0.0.1:8765/chat" -Method POST -Body $probeBody -ContentType "application/json" -UseBasicParsing -TimeoutSec 90
    Write-Host "Chat HTTP $($chat.StatusCode) - provider responded." -ForegroundColor Green
}
catch {
    $resp = $_.Exception.Response
    if ($resp) {
        $code = [int]$resp.StatusCode
        Write-Host "Chat HTTP $code (expected when provider fails)." -ForegroundColor Yellow
    }
    else {
        Write-Host "Chat request error: $($_.Exception.Message)" -ForegroundColor Yellow
    }
}

# Stop backend
if (-not $proc.HasExited) {
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
}
# Also kill any leftover on 8765 (best effort)
try {
    $conns = Get-NetTCPConnection -LocalPort 8765 -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        if ($c.OwningProcess) {
            Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
        }
    }
} catch { }

Write-Host ""
Write-Host "=== provider_diagnostics.log (last lines) ===" -ForegroundColor Cyan
if (Test-Path $DiagLog) {
    Get-Content $DiagLog -Tail 20
    Write-Host ""
    Write-Host "Full file:" -ForegroundColor Cyan
    Write-Host $DiagLog
}
else {
    Write-Host "(no diagnostics file written)" -ForegroundColor Red
}

Write-Host ""
Write-Host "Read the HTTP code in the log (401 key, 429 rate limit, 402 credits, etc.)." -ForegroundColor Cyan
Write-Host "You can open the file in Notepad - no need to hunt console windows." -ForegroundColor Cyan
Write-Host ""
