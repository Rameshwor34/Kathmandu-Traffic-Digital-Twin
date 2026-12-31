# Run after Ktdt.Editor.Valley4K.Run on the local Windows explorer build.
param([Parameter(Mandatory)][string]$Destination)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$source = Join-Path $root '.ktdt_cache/Valley4K'
$log = Get-Content -Raw -LiteralPath (Join-Path $root '.ktdt_cache/valley-uhd.log')
$proof = 'KTDT atlas verified 5258 unique building tiles and 1419 unique street batches'
if (!$log.Contains($proof) -or !$log.Contains('KTDT UHD finished 14 in') -or
    $log -match 'Exception:|Shader error|error CS\d+') { throw 'Incomplete render or unexpected coverage' }
$template = Join-Path $PSScriptRoot 'valley_gallery.html'
$gallery = Get-Content -LiteralPath $template -Raw -Encoding UTF8
$names = [regex]::Matches($gallery, "\['(\d{2}-[a-zA-Z]+)','") | ForEach-Object { $_.Groups[1].Value }
if (($names | Sort-Object -Unique).Count -ne 14) { throw 'Expected fourteen unique views' }
$manifest = Get-Content -LiteralPath (Join-Path $root '.ktdt_cache/explorer/manifest.json') -Raw | ConvertFrom-Json
$building = Get-Content -LiteralPath (Join-Path $root '.ktdt_cache/explorer/buildings.json') -Raw | ConvertFrom-Json
if ($manifest.roads.kilometres -ne 7581.65 -or $building.features -ne 556638 -or
    $building.height_sources.levels_from_similar_houses -ne 533651) { throw 'Revise gallery for changed inventory' }
$pins = Get-Content -LiteralPath (Join-Path $root 'configs/valley4k.sha256')
foreach ($pin in $pins) {
    if ($pin -notmatch '^([a-f0-9]{64})  ([\w.-]+)$') { throw 'Invalid asset pin' }
    $asset = Join-Path $root "unity/KTDT/Assets/StreamingAssets/Valley/$($Matches[2])"
    if ((Get-FileHash -LiteralPath $asset -Algorithm SHA256).Hash -ne $Matches[1]) { throw "Changed asset $asset" }
}
if (Test-Path -LiteralPath $Destination) { throw 'Choose a new directory to preserve existing exports' }
Add-Type -AssemblyName System.Drawing
$out = (New-Item -ItemType Directory -Path $Destination).FullName
$thumb = (New-Item -ItemType Directory -Path (Join-Path $out 'previews')).FullName
foreach ($name in $names) {
    $path = Join-Path $source "$name.png"
    $bytes = (Get-Item -LiteralPath $path).Length
    if ($log -notmatch "KTDT UHD $name 3840x2160 .* $bytes bytes") {throw "Stale file $path"}
    $im = [Drawing.Image]::FromFile($path)
    try {
        if ($im.Width -ne 3840 -or $im.Height -ne 2160) {throw "Unexpected dimensions $path"}
        $small = [Drawing.Bitmap]::new(384,216)
        $canvas = [Drawing.Graphics]::FromImage($small)
        try {
            $canvas.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $canvas.DrawImage($im,0,0,384,216)
            $small.Save((Join-Path $thumb "$name.jpg"),[Drawing.Imaging.ImageFormat]::Jpeg)
        } finally { $canvas.Dispose(); $small.Dispose() }
    } finally { $im.Dispose() }
    Copy-Item -LiteralPath $path -Destination $out
}
Copy-Item -LiteralPath $template -Destination (Join-Path $out 'index.html')
$log -split '\r?\n' | Where-Object { $_ -match '^KTDT (atlas|geometry|far tiles|UHD \d|UHD finished)' } |
    Set-Content -Encoding ascii -LiteralPath (Join-Path $out 'coverage.txt')
Copy-Item -LiteralPath (Join-Path $root 'docs/Valley4K.md') -Destination (Join-Path $out 'README.md')
$checks = Get-ChildItem -LiteralPath $out -Recurse -File | Sort-Object FullName | ForEach-Object {
    (Get-FileHash -LiteralPath $_.FullName).Hash.ToLowerInvariant() + '  ' + $_.FullName.Substring($out.Length+1).Replace('\','/')
}
$checks | Set-Content -Encoding ascii -LiteralPath (Join-Path $out 'SHA256SUMS.txt')
Write-Output "Exported and checked $($names.Count) views, $($checks.Count) files and $($pins.Count) source assets."
