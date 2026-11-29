# Shared Python resolver for NEXUS Windows helpers.
# REQUIRED: Python 3.11.x only. No automatic fallback to 3.12, 3.13, 3.15, etc.
#
# Usage (from another script in this folder):
#   . "$PSScriptRoot\Resolve-NexusPython.ps1"
#   $pyCmd = Get-NexusPythonCommand
#   if (-not $pyCmd) { exit 1 }

function Get-NexusPythonCommand {
    <#
    .SYNOPSIS
      Returns a command string that runs Python 3.11, or $null if unavailable.
    #>
    $candidates = @(
        "py -3.11",
        "python3.11",
        "python"
    )

    foreach ($candidate in $candidates) {
        try {
            $verOutput = & cmd.exe /c "$candidate --version" 2>&1 | Out-String
            if ($LASTEXITCODE -ne 0 -and $candidate -ne "python") {
                continue
            }
            # Accept only 3.11.x (patch may vary).
            if ($verOutput -match "Python 3\.11(\.\d+)?") {
                return $candidate
            }
            # Explicitly reject other 3.x (including 3.15) when `python` points elsewhere.
            if ($candidate -eq "python" -and $verOutput -match "Python 3\.(\d+)") {
                $minor = [int]$Matches[1]
                if ($minor -ne 11) {
                    continue
                }
            }
        } catch {
            continue
        }
    }
    return $null
}

function Write-NexusPythonRequirement {
    Write-Host "  Wymagany jest Python 3.11 (dokładnie linia 3.11.x)." -ForegroundColor Red
    Write-Host "  Skrypty NEXUS NIE używają automatycznie nowszych wersji (3.12, 3.13, 3.15, …)." -ForegroundColor Yellow
    Write-Host "  Pobierz 3.11: https://www.python.org/downloads/release/python-3119/" -ForegroundColor Yellow
    Write-Host "  Zaznacz 'Add python.exe to PATH'. Po instalacji otwórz NOWE okno PowerShell." -ForegroundColor Yellow
    Write-Host "  Sprawdzenie:  py -3.11 --version" -ForegroundColor Yellow
}
