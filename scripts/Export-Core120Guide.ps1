# Export a self-contained browser guide and a machine-local Unity editor shortcut.
param(
    [string]$Destination = (Join-Path ([Environment]::GetFolderPath('Desktop')) 'KTDT City Guide'),
    [string]$Unity = 'C:/Program Files/Unity/Hub/Editor/2022.3.62f3/Editor/Unity.exe'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$base = Join-Path $root '.ktdt_cache/core120'
$project = Join-Path $root 'unity/KTDT-HDRP'
if (Test-Path -LiteralPath $Destination) {throw 'Choose a new export folder to preserve the previous guide.'}
if (!(Test-Path -LiteralPath $Unity)) {throw 'Pass -Unity with the Unity editor path.'}
if (!(Select-String -LiteralPath "$base/Tour.log" -Pattern 'KTDT completed HDRP tour' -SimpleMatch -Quiet)) {throw 'Run the Tour first.'}
$movie = "$base/guide/Kathmandu-Journey-4K.mp4"
$map = "$base/guide/map.html"
if ((Get-Item -LiteralPath $map).Length -lt 1MB) {throw 'Generate the offline route map first.'}
function Get-GuideStream([string]$Path) {
    $info = ffprobe -v error -select_streams v:0 -show_streams -of json $Path | ConvertFrom-Json
    $s = $info.streams[0]
    if ($LASTEXITCODE -ne 0 -or $s.width -ne 3840 -or $s.height -ne 2160) {throw "Invalid UHD media $Path"}
    return $s
}
$s = Get-GuideStream $movie
if ($s.nb_frames -ne 600 -or $s.avg_frame_rate -ne '24/1') {throw 'Invalid journey sequence'}
$dir = (New-Item -ItemType Directory -Path $Destination).FullName
[void](New-Item -ItemType Directory -Path "$dir/previews")
foreach ($name in 'Boudhanath','Dharahara','Swayambhu','Ride','Rider','Overhead','Shops','Sunset','Ridges','Crossing') {
    $png = "$base/tour/$name.png"
    [void](Get-GuideStream $png)
    Copy-Item -LiteralPath $png -Destination $dir
    ffmpeg -nostdin -loglevel error -i $png -vf 'scale=1600:-2:flags=lanczos' -frames:v 1 -q:v 2 "$dir/previews/$name.jpg"
    if ($LASTEXITCODE -ne 0) {throw "Failed preview $name"}
}
Copy-Item -LiteralPath $movie,$map -Destination $dir
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $dir 'Launch Kathmandu in Unity.lnk'))
$shortcut.TargetPath = (Get-Item -LiteralPath $Unity).FullName
$shortcut.WorkingDirectory = $root
$shortcut.Arguments = '-projectPath "' + $project + '" -force-d3d11 -executeMethod Core120Studio.Launch -logFile "' + $base + '/CityGuide.log"'
$shortcut.Description = 'Open the Kathmandu city guide in Unity. Click Game and press Tab for routes.'
$shortcut.Save()
$html = Get-Content -LiteralPath "$PSScriptRoot/core120_guide.html" -Raw -Encoding utf8
if ((Test-Path -LiteralPath "$base/panoramax/manifest.json") -and (Test-Path -LiteralPath "$base/lookup.sqlite3")) {
    $options = @()
    if (Test-Path -LiteralPath "$base/comparison/models.json") { $options += '--models' }
    & "$root/.venv/Scripts/python.exe" "$PSScriptRoot/core120_panorama.py" @options --output "$dir/panoramas.html"
    if ($LASTEXITCODE -ne 0) {throw 'Panorama export failed'}
} else {
    $html = $html -replace '(?m)^<div id="panoramaLink">.*</div>\r?\n',''
}
[IO.File]::WriteAllText("$dir/index.html", $html, [Text.UTF8Encoding]::new($false))
$checks = Get-ChildItem -LiteralPath $dir -File -Recurse | Sort-Object FullName | ForEach-Object {
    $hash = (Get-FileHash -LiteralPath $_.FullName).Hash.ToLowerInvariant()
    $hash + '  ' + $_.FullName.Substring($dir.Length+1).Replace('\','/')
}
$checks | Set-Content -LiteralPath "$dir/SHA256SUMS.txt" -Encoding ascii
Write-Output "Exported $($checks.Count) files to $dir"
