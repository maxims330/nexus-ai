# NEXUS AI — lokalny test osobowosci (WYLACZNIE http://127.0.0.1:8765)
# Wymaga dzialajacego backendu z start-backend.ps1
#
#   powershell -ExecutionPolicy Bypass -File scripts\windows\run-personality-test.ps1

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

. "$PSScriptRoot\Resolve-NexusPython.ps1"

$Target = "http://127.0.0.1:8765"
$env:NEXUS_TEST_BASE_URL = $Target
# Twarda blokada zdalnych hostow po stronie skryptu Python - nie ustawiamy ALLOW_REMOTE

Write-Host ""
Write-Host "=== NEXUS: test osobowosci (lokalny) ===" -ForegroundColor Cyan
Write-Host "Cel: $Target"
Write-Host ""

$pyCmd = Get-NexusPythonCommand
if (-not $pyCmd) {
    Write-NexusPythonRequirement
    exit 1
}

Write-Host "Sprawdzam /health..."
try {
    $resp = Invoke-WebRequest -Uri "$Target/health" -UseBasicParsing -TimeoutSec 8
    Write-Host "  Backend OK (HTTP $($resp.StatusCode))" -ForegroundColor Green

    $coreReady = $true
    $clientAuthConfigured = $false
    try {
        $json = $resp.Content | ConvertFrom-Json
        if ($null -ne $json.core_ready) {
            $coreReady = [bool]$json.core_ready
        }
        if ($null -ne $json.client_auth_configured) {
            $clientAuthConfigured = [bool]$json.client_auth_configured
        }
    }
    catch {
        # Nie udalo sie sparsowac JSON - traktuj jako gotowy, skoro HTTP OK
        $coreReady = $true
    }

    if (-not $coreReady) {
        Write-Host "  core_ready=false - modele nie sa skonfigurowane w procesie uvicorn." -ForegroundColor Red
        Write-Host "  Zamknij backend (Ctrl+C) i uruchom ponownie scripts\windows\start-backend.ps1" -ForegroundColor Yellow
        exit 1
    }
    if (-not $clientAuthConfigured) {
        Write-Host "  Backend nie ma NEXUS_CLIENT_TOKEN. Uruchom ponownie start-backend.ps1." -ForegroundColor Red
        exit 1
    }
}
catch {
    Write-Host "  BLAD: Brak odpowiedzi z $Target" -ForegroundColor Red
    Write-Host "  1. Otworz osobne okno PowerShell" -ForegroundColor Yellow
    Write-Host "  2. Uruchom: powershell -ExecutionPolicy Bypass -File scripts\windows\start-backend.ps1" -ForegroundColor Yellow
    Write-Host "  3. Poczekaj na 'Uvicorn running'" -ForegroundColor Yellow
    Write-Host "  4. Wroc tutaj i uruchom ten skrypt ponownie" -ForegroundColor Yellow
    exit 1
}

Write-Host ""
Write-Host "Wklej token klienta wyświetlony w pierwszym oknie backendu (wpis jest ukryty)." -ForegroundColor Yellow
$clientSecure = Read-Host "NEXUS client token" -AsSecureString
if ($null -eq $clientSecure -or $clientSecure.Length -lt 32) {
    Write-Host "ERROR: Token klienta musi mieć co najmniej 32 znaki." -ForegroundColor Red
    exit 1
}
$clientBSTR = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($clientSecure)
try {
    $clientToken = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($clientBSTR)
}
finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($clientBSTR)
    $clientSecure.Dispose()
}
$env:NEXUS_CLIENT_TOKEN = $clientToken
$clientToken = $null

Write-Host "Uruchamiam scenariusze (single + multi-turn). To moze potrwac kilka minut..." -ForegroundColor Cyan
Write-Host "Raport JSON pojawi sie w scripts\reports\" -ForegroundColor Cyan
Write-Host ""

& cmd.exe /c "$pyCmd scripts\live_personality_check.py"
$code = $LASTEXITCODE
$env:NEXUS_CLIENT_TOKEN = $null

Write-Host ""
if ($code -eq 0) {
    Write-Host "Technicznie OK - ocen odpowiedzi recznie wedlug rubryki na koncu logu." -ForegroundColor Green
}
elseif ($code -eq 2) {
    Write-Host "Czesc scenariuszy bez odpowiedzi - sprawdz klucz/limity free-tier." -ForegroundColor Yellow
}
else {
    Write-Host "Tester zakonczyl sie kodem $code. Przeczytaj komunikaty powyzej." -ForegroundColor Red
}
exit $code
