# NEXUS AI - single entry point for Windows (PowerShell 5.1+)
# Double-click friendly: right-click -> Run with PowerShell
# Or from this folder:
#   powershell -ExecutionPolicy Bypass -File .\START-NEXUS.ps1
#
# Menu:
#   1 = diagnostics (find why /chat returns 502)
#   2 = start backend only
#   3 = personality test (backend must already be running)
#   4 = environment check only

$ErrorActionPreference = "Stop"
$RepoRoot = if ($PSScriptRoot) { $PSScriptRoot } else { Get-Location }
Set-Location $RepoRoot

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "         NEXUS AI - START MENU" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Folder: $RepoRoot"
Write-Host ""
Write-Host "  1) DIAGNOSTYKA  - uruchom backend, sprawdz /chat, zapisz blad do pliku"
Write-Host "  2) BACKEND      - tylko uruchom serwer lokalny (okno zostaje otwarte)"
Write-Host "  3) TEST OSOBOWOSCI - 14 scenariuszy (backend musi juz dzialac)"
Write-Host "  4) SPRAWDZ SRODOWISKO - Python, pliki, zaleznosci"
Write-Host "  0) Wyjscie"
Write-Host ""
$choice = Read-Host "Wybierz numer"

$win = Join-Path $RepoRoot "scripts\windows"

switch ($choice) {
    "1" {
        & powershell -ExecutionPolicy Bypass -File (Join-Path $win "run-diagnostics-once.ps1")
        exit $LASTEXITCODE
    }
    "2" {
        & powershell -ExecutionPolicy Bypass -File (Join-Path $win "start-backend.ps1")
        exit $LASTEXITCODE
    }
    "3" {
        & powershell -ExecutionPolicy Bypass -File (Join-Path $win "run-personality-test.ps1")
        exit $LASTEXITCODE
    }
    "4" {
        & powershell -ExecutionPolicy Bypass -File (Join-Path $win "check-env.ps1")
        exit $LASTEXITCODE
    }
    default {
        Write-Host "Koniec."
        exit 0
    }
}
