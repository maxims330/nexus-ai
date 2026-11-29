# NEXUS AI — start lokalnego backendu na Windows (127.0.0.1:8765)
# Klucz API jest wpisywany w tej sesji i NIE jest zapisywany do dysku ani repo.
#
# Uruchom z katalogu głównego repo:
#   powershell -ExecutionPolicy Bypass -File scripts\windows\start-backend.ps1

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

Write-Host ""
Write-Host "=== NEXUS: start lokalnego backendu ===" -ForegroundColor Cyan
Write-Host "Adres: http://127.0.0.1:8765  (tylko ten komputer)"
Write-Host "Klucz API NIE będzie zapisany w plikach projektu."
Write-Host ""

# Python
$pyCmd = $null
foreach ($candidate in @("py -3.11", "py -3", "python")) {
    try {
        $ver = Invoke-Expression "$candidate --version" 2>$null
        if ($ver -match "Python 3\.(\d+)") {
            if ([int]$Matches[1] -ge 10) { $pyCmd = $candidate; break }
        }
    } catch { }
}
if (-not $pyCmd) {
    Write-Host "BŁĄD: Brak Pythona 3.10+. Zainstaluj z python.org (Add to PATH)." -ForegroundColor Red
    exit 1
}
Write-Host "Python: $(Invoke-Expression "$pyCmd --version")" -ForegroundColor Green

# Zależności
Write-Host "Instaluję zależności z backend\requirements.txt (jeśli trzeba)..."
Invoke-Expression "$pyCmd -m pip install -r backend\requirements.txt"
if ($LASTEXITCODE -ne 0) {
    Write-Host "BŁĄD: pip install nie powiodło się." -ForegroundColor Red
    exit 1
}

# Wybór providera
Write-Host ""
Write-Host "Wybierz darmowego providera:" -ForegroundColor Cyan
Write-Host "  1) OpenRouter free  (domyślne)"
Write-Host "  2) Groq free (openai/gpt-oss-20b)"
$choice = Read-Host "Numer (1 lub 2, Enter = 1)"
if ([string]::IsNullOrWhiteSpace($choice)) { $choice = "1" }

Write-Host ""
Write-Host "Wklej klucz API (wpis będzie ukryty). Nic nie wklejaj na czacie ani do plików." -ForegroundColor Yellow
$secure = Read-Host "Klucz API" -AsSecureString
$BSTR = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $plainKey = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($BSTR)
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($BSTR)
}
if ([string]::IsNullOrWhiteSpace($plainKey)) {
    Write-Host "BŁĄD: Pusty klucz — przerwano." -ForegroundColor Red
    exit 1
}

if ($choice -eq "2") {
    $env:GROQ_API_KEY = $plainKey
    $env:NEXUS_FREE_MODELS = '[{ "name": "groq-oss-20b", "base_url": "https://api.groq.com/openai/v1", "api_key_env": "GROQ_API_KEY", "model": "openai/gpt-oss-20b", "free_tier_only": true, "timeout_seconds": 45 }]'
    $env:NEXUS_JUDGE_PROVIDER = "groq-oss-20b"
    Write-Host "Provider: Groq (klucz ustawiony w tej sesji, wartość nie jest drukowana)." -ForegroundColor Green
} else {
    $env:OPENROUTER_API_KEY = $plainKey
    $env:NEXUS_FREE_MODELS = '[{ "name": "openrouter-free", "base_url": "https://openrouter.ai/api/v1", "api_key_env": "OPENROUTER_API_KEY", "model": "openrouter/free", "free_tier_only": true, "timeout_seconds": 45 }]'
    $env:NEXUS_JUDGE_PROVIDER = "openrouter-free"
    Write-Host "Provider: OpenRouter free (klucz ustawiony w tej sesji, wartość nie jest drukowana)." -ForegroundColor Green
}

# Wyczyść lokalną kopię zmiennej w skrypcie
$plainKey = $null

Write-Host ""
Write-Host "Uruchamiam uvicorn. Zostaw to okno otwarte." -ForegroundColor Cyan
Write-Host "Gdy zobaczysz 'Uvicorn running on http://127.0.0.1:8765', otwórz DRUGIE okno PowerShell" -ForegroundColor Cyan
Write-Host "i uruchom:  scripts\windows\run-personality-test.ps1" -ForegroundColor Cyan
Write-Host "Zatrzymanie backendu: Ctrl+C w tym oknie." -ForegroundColor Yellow
Write-Host ""

Invoke-Expression "$pyCmd -m uvicorn backend.app:app --host 127.0.0.1 --port 8765"
