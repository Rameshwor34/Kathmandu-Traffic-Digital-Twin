# scripts/check_repository.ps1
#
# Single-command repository health check. Runs lint (if configured), the
# full test suite, and git diff --check. Exits non-zero on any failure so
# it can be used as a pre-commit / CI gate.
#
# Usage:
#   .\scripts\check_repository.ps1

$ErrorActionPreference = 'Stop'

$repoRoot = (Get-Item -Path "$PSScriptRoot\..").FullName
$venvPython = Join-Path $repoRoot '.venv\Scripts\python.exe'
$exitCode = 0

Write-Host "=== check_repository: $repoRoot ===" -ForegroundColor Cyan

# 1. git diff --check (whitespace / conflict markers)
Write-Host "`n[1/3] git diff --check" -ForegroundColor Green
$diffCheck = git diff --check
if ($LASTEXITCODE -ne 0) {
    Write-Host "FAIL: git diff --check reported issues" -ForegroundColor Red
    $diffCheck
    $exitCode = 1
} else {
    Write-Host "PASS: git diff --check clean"
}

# 2. working-tree status (report only; untracked ignored junk does not fail)
Write-Host "`n[2/3] git status --porcelain=v1" -ForegroundColor Green
git status --porcelain=v1

# 3. full test suite via the project venv
Write-Host "`n[3/3] pytest full suite (via .venv)" -ForegroundColor Green
if (-not (Test-Path -LiteralPath $venvPython)) {
    Write-Host "FAIL: venv python not found at $venvPython" -ForegroundColor Red
    $exitCode = 1
} else {
    $testTemp = Join-Path $env:TEMP ('kttd-check-' + [guid]::NewGuid().ToString())
    if (Test-Path -LiteralPath $testTemp) {
        throw "Refusing to reuse an existing test directory: $testTemp"
    }
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $pytest = & $venvPython -m pytest -q -p no:cacheprovider --basetemp $testTemp
    $pytest
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAIL: pytest suite did not pass" -ForegroundColor Red
        $exitCode = 1
    } else {
        Write-Host "PASS: pytest suite passed"
    }
}

# Lint status: no linter is declared in requirements.txt/requirements-dev.txt.
Write-Host "`n=== lint ====" -ForegroundColor Green
Write-Host "INFO: no linter (ruff/flake8/mypy) is declared in requirements*.txt; lint step skipped."

if ($exitCode -ne 0) {
    Write-Host "`nRESULT: FAILED (exit $exitCode)" -ForegroundColor Red
} else {
    Write-Host "`nRESULT: ALL CHECKS PASSED" -ForegroundColor Green
}
exit $exitCode
