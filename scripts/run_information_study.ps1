# Resume the full paired extension from existing route and metric caches.
param([ValidateRange(1,16)][int]$Workers = 6, [ValidateRange(1,32)][int]$Draws = 32)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$env:PYTHONPATH = "$root\.ktdt_cache\simlib;$root\src;$PSScriptRoot"
$env:SUMO_HOME = "$root\.venv\Lib\site-packages\sumo"
$env:PATH = "$root\.venv\Scripts;$env:SUMO_HOME\bin;$env:PATH"
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$python = Join-Path $root '.venv\Scripts\python.exe'
foreach ($tier in 'medium','low','high') {
    & $python scripts/run_r2.py prepare --tier $tier --workers $Workers
    if ($LASTEXITCODE -ne 0) { throw "Route generation failed for $tier" }
    & $python scripts/run_information.py --tier $tier --workers $Workers --draws $Draws
    if ($LASTEXITCODE -ne 0) { throw "Simulation failed for $tier" }
}
& $python scripts/analyse_information.py --draws $Draws
if ($LASTEXITCODE -ne 0) { throw 'Analysis failed' }
if ($Draws -eq 32) {
    & $python scripts/check_information.py
    if ($LASTEXITCODE -ne 0) { throw 'Sensitivity checks failed' }
}
