# NEXUS AI — sprawdzenie środowiska Windows (bez wypisywania sekretów)
# Uruchom z katalogu głównego repozytorium:
#   powershell -ExecutionPolicy Bypass -File scripts\windows\check-env.ps1

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $RepoRoot

Write-Host ""
Write-Host "=== NEXUS: sprawdzanie środowiska ===" -ForegroundColor Cyan
Write-Host "Katalog projektu: $RepoRoot"
Write-Host ""

$ok = $true

# --- Python ---
Write-Host "[1/5] Python..."
$pyCmd = $null
foreach ($candidate in @("py -3.11", "py -3", "python")) {
    try {
        $ver = Invoke-Expression "$candidate --version" 2>$null
        if ($ver -match "Python 3\.(\d+)") {
            $minor = [int]$Matches[1]
            if ($minor -ge 10) {
                $pyCmd = $candidate
                Write-Host "  OK: $ver (polecenie: $candidate)" -ForegroundColor Green
                break
            }
        }
    } catch { }
}
if (-not $pyCmd) {
    Write-Host "  BŁĄD: Nie znaleziono Pythona 3.10+ (zalecany 3.11)." -ForegroundColor Red
    Write-Host "  Pobierz: https://www.python.org/downloads/  (zaznacz 'Add python.exe to PATH')" -ForegroundColor Yellow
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
    } else {
        Write-Host "  BŁĄD: brak $rel — czy jesteś w sklonowanym repo NEXUS AI?" -ForegroundColor Red
        $ok = $false
    }
}

# --- Zależności Python ---
Write-Host "[3/5] Zależności (fastapi, uvicorn, pydantic)..."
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
        $out = Invoke-Expression "$pyCmd `"$tmp`"" 2>&1 | Out-String
        if ($LASTEXITCODE -eq 0 -and $out -match "OK") {
            Write-Host "  OK: fastapi, uvicorn, pydantic zainstalowane" -ForegroundColor Green
        } else {
            Write-Host "  BRAK zależności. Zainstaluj:" -ForegroundColor Yellow
            Write-Host "    $pyCmd -m pip install -r backend\requirements.txt" -ForegroundColor Yellow
            $ok = $false
        }
    } catch {
        Write-Host "  Nie udało się sprawdzić pakietów. Zainstaluj:" -ForegroundColor Yellow
        Write-Host "    $pyCmd -m pip install -r backend\requirements.txt" -ForegroundColor Yellow
        $ok = $false
    } finally {
        Remove-Item $tmp -ErrorAction SilentlyContinue
    }
}

# --- Zmienne środowiskowe (tylko obecność, BEZ wartości) ---
Write-Host "[4/5] Zmienne środowiskowe (bez pokazywania wartości)..."
function Test-EnvPresent([string]$Name) {
    $val = [Environment]::GetEnvironmentVariable($Name, "Process")
    if ([string]::IsNullOrWhiteSpace($val)) {
        $val = [Environment]::GetEnvironmentVariable($Name, "User")
    }
    return -not [string]::IsNullOrWhiteSpace($val)
}

$keyPresent = (Test-EnvPresent "OPENROUTER_API_KEY") -or (Test-EnvPresent "GROQ_API_KEY")
$modelsPresent = Test-EnvPresent "NEXUS_FREE_MODELS"

if ($keyPresent) {
    Write-Host "  OK: wykryto klucz providera (OPENROUTER_API_KEY lub GROQ_API_KEY)" -ForegroundColor Green
} else {
    Write-Host "  BRAK klucza w bieżącej sesji PowerShell." -ForegroundColor Yellow
    Write-Host "  Użyj scripts\windows\start-backend.ps1 — zapyta o klucz bezpiecznie." -ForegroundColor Yellow
}
if ($modelsPresent) {
    Write-Host "  OK: NEXUS_FREE_MODELS jest ustawione" -ForegroundColor Green
} else {
    Write-Host "  BRAK NEXUS_FREE_MODELS w tej sesji (start-backend.ps1 ustawi domyślne)." -ForegroundColor Yellow
}

# --- Lokalny backend ---
Write-Host "[5/5] Lokalny backend http://127.0.0.1:8765 ..."
try {
    $resp = Invoke-WebRequest -Uri "http://127.0.0.1:8765/health" -UseBasicParsing -TimeoutSec 5
    Write-Host "  OK: backend odpowiada (HTTP $($resp.StatusCode))" -ForegroundColor Green
    try {
        $json = $resp.Content | ConvertFrom-Json
        if ($null -ne $json.core_ready) {
            if ($json.core_ready) {
                Write-Host "  OK: core_ready = true" -ForegroundColor Green
            } else {
                Write-Host "  UWAGA: core_ready = false — brak poprawnej konfiguracji modeli w procesie uvicorn." -ForegroundColor Yellow
                Write-Host "  Zatrzymaj backend i uruchom ponownie przez start-backend.ps1." -ForegroundColor Yellow
            }
        }
    } catch { }
} catch {
    Write-Host "  Backend NIE działa na porcie 8765." -ForegroundColor Yellow
    Write-Host "  Następny krok: scripts\windows\start-backend.ps1" -ForegroundColor Yellow
}

Write-Host ""
if ($ok) {
    Write-Host "Podsumowanie: środowisko bazowe wygląda dobrze." -ForegroundColor Green
    Write-Host "Kolejność: 1) start-backend.ps1  2) run-personality-test.ps1" -ForegroundColor Cyan
    exit 0
} else {
    Write-Host "Podsumowanie: popraw błędy powyżej, potem uruchom ten skrypt ponownie." -ForegroundColor Red
    exit 1
}
