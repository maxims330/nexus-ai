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
    try {
        $json = $resp.Content | ConvertFrom-Json
        if ($null -ne $json.core_ready) {
            $coreReady = [bool]$json.core_ready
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
Write-Host "Uruchamiam scenariusze (single + multi-turn). To moze potrwac kilka minut..." -ForegroundColor Cyan
Write-Host "Raport JSON pojawi sie w scripts\reports\" -ForegroundColor Cyan
Write-Host ""

& cmd.exe /c "$pyCmd scripts\live_personality_check.py"
$code = $LASTEXITCODE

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
