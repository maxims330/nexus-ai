# NEXUS AI — sprawdzenie środowiska Windows (bez wypisywania sekretów)
# Uruchom z katalogu głównego repozytorium:
#   powershell -ExecutionPolicy Bypass -File scripts\windows\check-env.ps1

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

. "$PSScriptRoot\Resolve-NexusPython.ps1"

Write-Host ""
Write-Host "=== NEXUS: sprawdzanie srodowiska ===" -ForegroundColor Cyan
Write-Host "Katalog projektu: $RepoRoot"
Write-Host ""

$ok = $true

# --- Python 3.11 only ---
Write-Host "[1/5] Python 3.11..."
$pyCmd = Get-NexusPythonCommand
if ($pyCmd) {
    $ver = & cmd.exe /c "$pyCmd --version" 2>&1 | Out-String
    Write-Host "  OK: $($ver.Trim()) (polecenie: $pyCmd)" -ForegroundColor Green
}
else {
    Write-NexusPythonRequirement
    $ok = $false
}

# --- Pliki projektu ---
Write-Host "[2/5] Pliki projektu..."
$required = @(
    "backend\app.py",
    "backend\requirements.txt",
    "scripts\live_personality_check.py"
)
foreach ($rel in $required) {
    $full = Join-Path $RepoRoot $rel
    if (Test-Path $full) {
        Write-Host "  OK: $rel" -ForegroundColor Green
    }
    else {
        Write-Host "  BLAD: brak $rel - czy jestes w sklonowanym repo NEXUS AI?" -ForegroundColor Red
        $ok = $false
    }
}

# --- Zaleznosci Python ---
Write-Host "[3/5] Zaleznosci (fastapi, uvicorn, pydantic)..."
if ($pyCmd) {
    $checkCode = @'
import importlib.util
mods = ["fastapi", "uvicorn", "pydantic"]
missing = [m for m in mods if importlib.util.find_spec(m) is None]
if missing:
    print("MISSING:" + ",".join(missing))
    raise SystemExit(1)
print("OK")
'@
    $tmp = Join-Path $env:TEMP "nexus_dep_check.py"
    Set-Content -Path $tmp -Value $checkCode -Encoding UTF8
    try {
        $out = & cmd.exe /c "$pyCmd `"$tmp`"" 2>&1 | Out-String
        if (($LASTEXITCODE -eq 0) -and ($out -match "OK")) {
            Write-Host "  OK: fastapi, uvicorn, pydantic zainstalowane" -ForegroundColor Green
        }
        else {
            Write-Host "  BRAK zaleznosci. Zainstaluj:" -ForegroundColor Yellow
            Write-Host "    $pyCmd -m pip install -r backend\requirements.txt" -ForegroundColor Yellow
            $ok = $false
        }
    }
    catch {
        Write-Host "  Nie udalo sie sprawdzic pakietow. Zainstaluj:" -ForegroundColor Yellow
        Write-Host "    $pyCmd -m pip install -r backend\requirements.txt" -ForegroundColor Yellow
        $ok = $false
    }
    finally {
        Remove-Item $tmp -ErrorAction SilentlyContinue
    }
}

# --- Zmienne srodowiskowe (tylko obecnosc, BEZ wartosci) ---
Write-Host "[4/5] Zmienne srodowiskowe (bez pokazywania wartosci)..."
function Test-EnvPresent {
    param([string]$Name)
    $val = [Environment]::GetEnvironmentVariable($Name, "Process")
    if ([string]::IsNullOrWhiteSpace($val)) {
        $val = [Environment]::GetEnvironmentVariable($Name, "User")
    }
    return -not [string]::IsNullOrWhiteSpace($val)
}

$keyPresent = Test-EnvPresent -Name "OPENROUTER_API_KEY"
$modelsPresent = Test-EnvPresent -Name "NEXUS_FREE_MODELS"

if ($keyPresent) {
    Write-Host "  OK: wykryto OPENROUTER_API_KEY" -ForegroundColor Green
}
else {
    Write-Host "  BRAK klucza w biezacej sesji PowerShell." -ForegroundColor Yellow
    Write-Host "  Uzyj scripts\windows\start-backend.ps1 - zapyta o klucz bezpiecznie." -ForegroundColor Yellow
}

if ($modelsPresent) {
    Write-Host "  OK: NEXUS_FREE_MODELS jest ustawione" -ForegroundColor Green
}
else {
    Write-Host "  BRAK NEXUS_FREE_MODELS w tej sesji (start-backend.ps1 ustawi domyslne)." -ForegroundColor Yellow
}

# --- Lokalny backend ---
Write-Host "[5/5] Lokalny backend http://127.0.0.1:8765 ..."
$backendOk = $false
try {
    $resp = Invoke-WebRequest -Uri "http://127.0.0.1:8765/health" -UseBasicParsing -TimeoutSec 5
    $backendOk = $true
    Write-Host "  OK: backend odpowiada (HTTP $($resp.StatusCode))" -ForegroundColor Green

    $coreReady = $null
    $clientAuthConfigured = $null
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
        # JSON parse failed - health responded but body is not JSON; not fatal for this check
        $coreReady = $null
    }

    if ($null -eq $coreReady) {
        Write-Host "  UWAGA: nie udalo sie odczytac core_ready z /health." -ForegroundColor Yellow
    }
    elseif ($coreReady) {
        Write-Host "  OK: core_ready = true" -ForegroundColor Green
    }
    else {
        Write-Host "  UWAGA: core_ready = false - brak poprawnej konfiguracji modeli w procesie uvicorn." -ForegroundColor Yellow
        Write-Host "  Zatrzymaj backend i uruchom ponownie przez start-backend.ps1." -ForegroundColor Yellow
    }
    if ($null -eq $clientAuthConfigured) {
        Write-Host "  UWAGA: nie udalo sie odczytac client_auth_configured z /health." -ForegroundColor Yellow
    }
    elseif ($clientAuthConfigured) {
        Write-Host "  OK: backend wymaga prywatnego tokenu klienta (ustaw go tez w aplikacji)." -ForegroundColor Green
    }
    else {
        Write-Host "  BRAK NEXUS_CLIENT_TOKEN w backendzie. Uruchom ponownie start-backend.ps1." -ForegroundColor Yellow
    }
}
catch {
    Write-Host "  Backend NIE dziala na porcie 8765." -ForegroundColor Yellow
    Write-Host "  Nastepny krok: scripts\windows\start-backend.ps1" -ForegroundColor Yellow
}

Write-Host ""
if ($ok) {
    Write-Host "Podsumowanie: srodowisko bazowe wyglada dobrze." -ForegroundColor Green
    Write-Host "Kolejnosc: 1) start-backend.ps1  2) run-personality-test.ps1" -ForegroundColor Cyan
    exit 0
}
else {
    Write-Host "Podsumowanie: popraw bledy powyzej, potem uruchom ten skrypt ponownie." -ForegroundColor Red
    exit 1
}
