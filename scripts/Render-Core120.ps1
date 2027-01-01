# Local native UHD rendering in the separate HDRP authoring project.
param(
    [ValidateSet('Fly','Render','Check','Tour','Journey','Ride','Ride4K','Endurance','Compare')][string]$Mode = 'Render',
    [string]$Unity = 'C:/Program Files/Unity/Hub/Editor/2022.3.62f3/Editor/Unity.exe'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$project = Join-Path $root 'unity/KTDT-HDRP'
$base = Join-Path $root '.ktdt_cache/core120'
$python = Join-Path $root '.venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $python)) { $python = 'python' }
& $python (Join-Path $PSScriptRoot 'bake_core120.py') --verify-only
if ($LASTEXITCODE -ne 0) {throw 'Rebuild or restore the complete set of verified building tiles first'}
if ($Mode -eq 'Compare' -and !(Test-Path "$base/panoramax/manifest.json")) {throw 'Use scripts/core120_panorama.py --fetch first'}
if ($Mode -in 'Check','Tour','Journey','Ride','Ride4K','Endurance','Compare') {
    $graph = Get-Content -Raw -LiteralPath (Join-Path $root 'research/results/explorer/routes.json') | ConvertFrom-Json
    if ((Get-FileHash -LiteralPath (Join-Path $base 'navigation.bin')).Hash -ne $graph.sha256) {throw 'Use scripts/core120_routes.py first'}
    foreach($name in 'map.png','places.json'){if(!(Test-Path -LiteralPath (Join-Path $base $name))){throw 'Use scripts/core120_places.py first'}}
}
if ($Mode -eq 'Check') {
    $verified = Get-Content -Raw -LiteralPath (Join-Path $root 'research/results/explorer/lanes.json') | ConvertFrom-Json
    if ((Get-FileHash -LiteralPath (Join-Path $base 'lanes.bin')).Hash -ne $verified.model_layer.sha256 -or
        (Get-FileHash -LiteralPath (Join-Path $base 'traffic.json')).Hash -ne $verified.hashes.'traffic.json') {
        throw 'Run scripts/core120_lanes.py against the pinned replay'
    }
}
foreach ($file in 'traffic.json','patches.json','tiles.json','dallu.png','chakupat.png') {
    if (!(Test-Path -LiteralPath (Join-Path $base $file))) {throw "Missing core data $file"}
}
if ((Get-PSDrive -Name ([IO.Path]::GetPathRoot($project).Substring(0,1))).Free -lt 5GB) {throw 'Insufficient render headroom'}
if (Test-Path -LiteralPath (Join-Path $project 'Temp/UnityLockfile')) {
    $busy = Get-CimInstance Win32_Process -Filter "Name = 'Unity.exe'" | Where-Object { $_.CommandLine -like '*KTDT-HDRP*' }
    if ($busy) {throw 'HDRP editor is already open'}
}
$log = Join-Path $base "$Mode.log"
$metrics = Join-Path $base "$Mode.csv"
$gpu = Get-Command nvidia-smi -ErrorAction SilentlyContinue
$clock = [Diagnostics.Stopwatch]::StartNew()
$p = Start-Process -FilePath $Unity -ArgumentList @('-batchmode','-force-d3d11','-projectPath',('"' + $project + '"'),'-executeMethod',"Core120Studio.$Mode",'-logFile',('"' + $log + '"')) -WindowStyle Hidden -PassThru
"seconds,editor_ws_bytes,editor_private_bytes,gpu_MiB,util_pct" | Set-Content -LiteralPath $metrics -Encoding ascii
while (!$p.HasExited) {
    $mem = ','
    if ($gpu) {
        $sample = & $gpu.Source --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits --id=0
        if ($sample) { $mem = $sample.Trim().Replace(' ','') }
    }
    if ($p.HasExited) { break }
    $p.Refresh()
    $seconds = $clock.Elapsed.TotalSeconds.ToString('F3',[Globalization.CultureInfo]::InvariantCulture)
    "$seconds,$($p.WorkingSet64),$($p.PrivateMemorySize64),$mem" | Add-Content -Encoding ascii -LiteralPath $metrics
    $null = $p.WaitForExit(750)
}
$p.WaitForExit()
$record = Get-Content -LiteralPath $log -Raw
if ($p.ExitCode -ne 0 -or $record -notmatch 'KTDT completed HDRP' -or $record -match 'error CS[0-9]|Shader error|Exception:') {
    throw "Render error. Inspect $log"
}
if ($Mode -eq 'Fly') {
    for ($i=0; $i -lt 864; $i++) {
        $file = Join-Path $base ('frames/Flight-{0:0000}.jpg' -f $i)
        if ((Get-Item -LiteralPath $file).Length -lt 150000) { throw "Inspect frame $i" }
    }
}
Write-Output "Verified $Mode in $($clock.Elapsed.TotalSeconds) seconds, peak Unity working set $($p.PeakWorkingSet64) bytes."
