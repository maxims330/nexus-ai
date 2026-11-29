# NEXUS AI — lokalny test osobowości (WYŁĄCZNIE http://127.0.0.1:8765)
# Wymaga działającego backendu z start-backend.ps1
#
#   powershell -ExecutionPolicy Bypass -File scripts\windows\run-personality-test.ps1

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

. "$PSScriptRoot\Resolve-NexusPython.ps1"

$Target = "http://127.0.0.1:8765"
$env:NEXUS_TEST_BASE_URL = $Target
# Twarda blokada zdalnych hostów po stronie skryptu Python — nie ustawiamy ALLOW_REMOTE

Write-Host ""
Write-Host "=== NEXUS: test osobowości (lokalny) ===" -ForegroundColor Cyan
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
    try {
        $json = $resp.Content | ConvertFrom-Json
        if ($json.core_ready -eq $false) {
            Write-Host "  core_ready=false — modele nie są skonfigurowane w procesie uvicorn." -ForegroundColor Red
            Write-Host "  Zamknij backend (Ctrl+C) i uruchom ponownie scripts\windows\start-backend.ps1" -ForegroundColor Yellow
            exit 1
        }
    } catch { }
} catch {
    Write-Host "  BŁĄD: Brak odpowiedzi z $Target" -ForegroundColor Red
    Write-Host "  1. Otwórz osobne okno PowerShell" -ForegroundColor Yellow
    Write-Host "  2. Uruchom: powershell -ExecutionPolicy Bypass -File scripts\windows\start-backend.ps1" -ForegroundColor Yellow
    Write-Host "  3. Poczekaj na 'Uvicorn running'" -ForegroundColor Yellow
    Write-Host "  4. Wróć tutaj i uruchom ten skrypt ponownie" -ForegroundColor Yellow
    exit 1
}

Write-Host ""
Write-Host "Uruchamiam scenariusze (single + multi-turn). To może potrwać kilka minut..." -ForegroundColor Cyan
Write-Host "Raport JSON pojawi się w scripts\reports\" -ForegroundColor Cyan
Write-Host ""

& cmd.exe /c "$pyCmd scripts\live_personality_check.py"
$code = $LASTEXITCODE

Write-Host ""
if ($code -eq 0) {
    Write-Host "Technicznie OK — oceń odpowiedzi ręcznie według rubryki na końcu logu." -ForegroundColor Green
} elseif ($code -eq 2) {
    Write-Host "Część scenariuszy bez odpowiedzi — sprawdź klucz/limity free-tier." -ForegroundColor Yellow
} else {
    Write-Host "Tester zakończył się kodem $code. Przeczytaj komunikaty powyżej." -ForegroundColor Red
}
exit $code
