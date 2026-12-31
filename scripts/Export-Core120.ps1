# Create a standalone, local gallery. Keep data providers and experimental status visible.
param([Parameter(Mandatory)][string]$Destination)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$base = Join-Path $root '.ktdt_cache/core120'
$renders = Join-Path $base 'renders'
$film = Join-Path $renders 'Kathmandu-Core120-4K.mp4'
$names = @('Narayanhiti','Street','Corridor','Patan','Central','Bagmati','Dallu','Chakupat','Extent')
$log = Get-Content -Raw -LiteralPath (Join-Path $base 'Render.log')
if (!$log.Contains('KTDT completed HDRP')) { throw 'Unity has not completed the native captures' }
if (!(Test-Path -LiteralPath $film)) {throw 'Encode the film first'}
if (Test-Path -LiteralPath $Destination) { throw 'Choose a new output directory' }
$v = (ffprobe -v error -select_streams v:0 -show_streams -of json $film | ConvertFrom-Json).streams[0]
if ($v.width -ne 3840 -or $v.height -ne 2160 -or $v.nb_frames -ne 864 -or $v.avg_frame_rate -ne '24/1') {
    throw 'Expected the 36-second native UHD film at 24 fps'
}
$grid = Get-Content -LiteralPath (Join-Path $base 'agreement.csv') | Select-Object -Skip 1
if ($grid.Count -ne 525) {throw 'Expected 525 geographic tiles'}
for ($i=0;$i -lt $grid.Count;$i++) {
    if ($grid[$i] -notmatch "^$i(,[0-9]+){6}$") { throw "Check agreement row $i" }
    [int[]]$row = $grid[$i].Split(',')
    if ($row[1] -ne (328665+480*($i%25)) -or $row[2] -ne (3069975-480*[Math]::Floor($i/25)) -or
        $row[5] -gt [Math]::Min($row[3],$row[4]) -or $row[6] -ne ($row[3]+$row[4]-$row[5]) -or
        $row[6] -gt 480*480) {throw "Invalid tile coordinates or areas at row $i"}
}
$json = '[['+($grid -join '],[')+']]'
$survey = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $base 'survey.json')
$sites = ($survey | ConvertFrom-Json).sites
$audit = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $base 'audit.json') | ConvertFrom-Json
foreach ($name in 'dallu','chakupat') {
    $meta = $audit.patches | Where-Object name -eq $name
    $source = Join-Path $base "$name.png"
    $dims = ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 $source
    if ((Get-FileHash -LiteralPath $source).Hash -ne $meta.render_sha256 -or
        $dims -ne "$($sites.$name.width),$($sites.$name.height)" -or
        [math]::Abs($meta.valid_m2 - $sites.$name.stats.valid_m2) -gt 0.02) {throw "Check $name survey registration"}
}
$out = (New-Item -ItemType Directory -Path $Destination).FullName
$photos = (New-Item -ItemType Directory -Path (Join-Path $out 'surveys')).FullName
foreach ($name in 'dallu','chakupat') {
    Copy-Item -LiteralPath (Join-Path $base "$name.png") -Destination $photos
}
$overlay = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'core120_survey.html') -Raw -Encoding UTF8
$overlay.Replace('/*SURVEY*/{}',$survey.Replace('<','\u003c')) | Set-Content -Encoding utf8NoBOM -LiteralPath (Join-Path $out 'survey.html')
Copy-Item -LiteralPath (Join-Path $root 'docs/CDLA-Permissive-2.0.md') -Destination $out
Copy-Item -LiteralPath (Join-Path $root 'research/results/explorer/survey.json') -Destination $out
$thumb = (New-Item -ItemType Directory -Path (Join-Path $out 'previews')).FullName
$template = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'core120_gallery.html') -Raw -Encoding UTF8
$template.Replace('/*TILES*/[]',$json) | Set-Content -Encoding utf8NoBOM -LiteralPath (Join-Path $out 'index.html')
Copy-Item -LiteralPath $film -Destination $out
foreach ($name in $names) {
    $path = Join-Path $renders "$name.png"
    $size = (Get-Item -LiteralPath $path).Length
    if (!$log.Contains("KTDT native HDRP $name.png $size bytes")) {throw "Review $name export"}
    $info = ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 $path
    if ($info -ne '3840,2160') {throw "Unexpected size of $name"}
    Copy-Item -LiteralPath $path -Destination $out
    ffmpeg -nostdin -loglevel error -i $path -frames:v 1 -vf 'scale=864:-2:flags=lanczos' -q:v 3 (Join-Path $thumb "$name.jpg")
    if ($LASTEXITCODE -ne 0) {throw "Check thumbnail for $name"}
}
foreach ($file in 'agreement.csv','agreement.json','audit.json','Fly.csv','Render.csv') {
    Copy-Item -LiteralPath (Join-Path $base $file) -Destination $out
}
Copy-Item -LiteralPath (Join-Path $root 'research/results/explorer/core120.json') -Destination $out
Copy-Item -LiteralPath (Join-Path $root 'docs/Core120Export.md') -Destination (Join-Path $out 'README.md')
$checks = Get-ChildItem -LiteralPath $out -File -Recurse | Sort-Object FullName | ForEach-Object {
    (Get-FileHash -LiteralPath $_.FullName).Hash.ToLowerInvariant() + '  ' + $_.FullName.Substring($out.Length+1).Replace('\','/')
}
$checks | Set-Content -LiteralPath (Join-Path $out 'SHA256SUMS.txt') -Encoding ascii
Write-Output "Exported $($checks.Count) files to $out"
