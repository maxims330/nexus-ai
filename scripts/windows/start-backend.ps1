# NEXUS AI — start lokalnego backendu na Windows (127.0.0.1:8765)
# Klucz API jest wpisywany w tej sesji i NIE jest zapisywany do dysku ani repo.
#
# Uruchom z katalogu głównego repo:
#   powershell -ExecutionPolicy Bypass -File scripts\windows\start-backend.ps1

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

. "$PSScriptRoot\Resolve-NexusPython.ps1"

Write-Host ""
Write-Host "=== NEXUS: start lokalnego backendu ===" -ForegroundColor Cyan
Write-Host "Adres: http://127.0.0.1:8765  (tylko ten komputer)"
Write-Host "Klucz API NIE będzie zapisany w plikach projektu."
Write-Host ""

$pyCmd = Get-NexusPythonCommand
if (-not $pyCmd) {
    Write-NexusPythonRequirement
    exit 1
}
$ver = & cmd.exe /c "$pyCmd --version" 2>&1 | Out-String
Write-Host "Python: $($ver.Trim()) ($pyCmd)" -ForegroundColor Green

Write-Host "Instaluję zależności z backend\requirements.txt (jeśli trzeba)..."
& cmd.exe /c "$pyCmd -m pip install -r backend\requirements.txt"
if ($LASTEXITCODE -ne 0) {
    Write-Host "BŁĄD: pip install nie powiodło się." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Wybierz darmowego providera:" -ForegroundColor Cyan
Write-Host "  1) OpenRouter free  (domyślne)"
Write-Host "  2) Groq free (openai/gpt-oss-20b)"
$choice = Read-Host "Numer (1 lub 2, Enter = 1)"
if ([string]::IsNullOrWhiteSpace($choice)) { $choice = "1" }

Write-Host ""
Write-Host "Wklej klucz API (wpis będzie ukryty). Nic nie wklejaj na czacie ani do plików." -ForegroundColor Yellow
$secure = Read-Host "Klucz API" -AsSecureString
if ($null -eq $secure -or $secure.Length -eq 0) {
    Write-Host "BŁĄD: Pusty klucz — przerwano." -ForegroundColor Red
    exit 1
}

$BSTR = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $plainKey = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($BSTR)
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($BSTR)
}
$secure.Dispose()
$secure = $null

if ([string]::IsNullOrWhiteSpace($plainKey)) {
    Write-Host "BŁĄD: Pusty klucz — przerwano." -ForegroundColor Red
    exit 1
}

# Konfiguracja zgodna z nexus_core.engine.ProviderConfig / from_env:
# - OpenRouter: model openrouter/free lub *:free, host openrouter.ai
# - Groq: model z _GROQ_FREE_MODELS, host api.groq.com
# - api_key_env wskazuje nazwę zmiennej, z której from_env czyta sekret
if ($choice -eq "2") {
    $env:GROQ_API_KEY = $plainKey
    $env:NEXUS_FREE_MODELS = '[{ "name": "groq-oss-20b", "base_url": "https://api.groq.com/openai/v1", "api_key_env": "GROQ_API_KEY", "model": "openai/gpt-oss-20b", "free_tier_only": true, "timeout_seconds": 45 }]'
    $env:NEXUS_JUDGE_PROVIDER = "groq-oss-20b"
    Write-Host "Provider: Groq (klucz tylko w tej sesji; wartość nie jest drukowana)." -ForegroundColor Green
} else {
    $env:OPENROUTER_API_KEY = $plainKey
    $env:NEXUS_FREE_MODELS = '[{ "name": "openrouter-free", "base_url": "https://openrouter.ai/api/v1", "api_key_env": "OPENROUTER_API_KEY", "model": "openrouter/free", "free_tier_only": true, "timeout_seconds": 45 }]'
    $env:NEXUS_JUDGE_PROVIDER = "openrouter-free"
    Write-Host "Provider: OpenRouter free (klucz tylko w tej sesji; wartość nie jest drukowana)." -ForegroundColor Green
}

# Usuń lokalną kopię plaintext jak najszybciej (proces dziedziczy env przy starcie uvicorn).
$plainKey = $null

Write-Host ""
Write-Host "Uruchamiam uvicorn. Zostaw to okno otwarte." -ForegroundColor Cyan
Write-Host "Gdy zobaczysz 'Uvicorn running on http://127.0.0.1:8765', otwórz DRUGIE okno PowerShell" -ForegroundColor Cyan
Write-Host "i uruchom:  scripts\windows\run-personality-test.ps1" -ForegroundColor Cyan
Write-Host "Zatrzymanie backendu: Ctrl+C w tym oknie." -ForegroundColor Yellow
Write-Host ""

& cmd.exe /c "$pyCmd -m uvicorn backend.app:app --host 127.0.0.1 --port 8765"
