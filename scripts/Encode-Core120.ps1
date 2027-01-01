# Native UHD editor sequences at 24 fps, no audio.
param([switch]$Software,[switch]$Journey)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Push-Location $root
try {
    $base = '.ktdt_cache/core120'
    $out = "$base/renders/Kathmandu-Core120-4K.mp4"
    $frames = 'frames/Flight'
    $count = 864
    $log = 'Fly'
    $marker = 'KTDT completed HDRP'
    $captions = 'core120_film'
    $fade = '35.2'
    $title = 'Kathmandu Valley | 120.96 km² study'
    $credit = 'Unity HDRP. Synthetic traffic. Dallu by Raj, OpenAerialMap, CC BY 4.0. OSM contributors, ODbL. Source details in the accompanying README.'
    if ($Journey) {
        [void][IO.Directory]::CreateDirectory((Join-Path $root "$base/guide"))
        $out = "$base/guide/Kathmandu-Journey-4K.mp4"
        $frames = 'journey/Journey'
        $count = 600
        $log = 'Journey'
        $marker = 'KTDT completed HDRP journey'
        $captions = 'core120_journey'
        $fade = '24.2'
        $title = 'Kathmandu | From street to skyline'
        $credit = 'Unity HDRP. Synthetic traffic. OSM contributors, ODbL. Modified Copernicus Sentinel data 2026 and WorldDEM-30. See the city guide for details.'
    }
    if (Test-Path -LiteralPath $out) { throw "Preserve the previous film before re-encoding $out" }
    if (!(Select-String -LiteralPath "$base/$log.log" -Pattern $marker -SimpleMatch -Quiet)) {
        throw 'Wait for Unity to confirm the last frame'
    }
    $sequence = Get-ChildItem -Path "$base/$frames-*.jpg" | Sort-Object Name
    if ($sequence.Count -ne $count) { throw "Expected $count frames" }
    for ($i=0; $i -lt $count; $i++) {
        if ($sequence[$i].Name -ne (("{0}-{1:0000}.jpg") -f (Split-Path $frames -Leaf),$i) -or $sequence[$i].Length -lt 150000) {
            throw "Invalid or missing frame $i"
        }
    }
    $codec = @('-c:v','h264_nvenc','-preset','p6','-rc','vbr','-cq','17','-b:v','42M','-maxrate','85M','-bufsize','130M')
    if ($Software) { $codec = @('-c:v','libx264','-threads','6','-preset','fast','-crf','17') }
    $tmp = "$base/Kathmandu-$([Guid]::NewGuid()).mp4"
    $filters = "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p,ass=scripts/$captions.ass,fade=t=in:st=0:d=0.55,fade=t=out:st=${fade}:d=0.8"
    ffmpeg -nostdin -hide_banner -loglevel error -framerate 24 -start_number 0 -i "$base/$frames-%04d.jpg" -an -frames:v $count -vf $filters @codec -color_primaries bt709 -color_trc bt709 -colorspace bt709 -movflags +faststart -metadata "title=$title" -metadata "comment=$credit" $tmp
    if ($LASTEXITCODE -ne 0) {throw 'Encoder failed. Use -Software if hardware encoding is unavailable.'}
    $s = (ffprobe -v error -select_streams v:0 -show_streams -of json $tmp | ConvertFrom-Json).streams[0]
    if ($s.width -ne 3840 -or $s.height -ne 2160 -or $s.nb_frames -ne $count -or $s.avg_frame_rate -ne '24/1') {
        throw 'Unexpected output dimensions, count or rate'
    }
    ffmpeg -nostdin -loglevel error -xerror -i $tmp -f null -
    if ($LASTEXITCODE -ne 0) { throw 'Could not decode all frames' }
    Move-Item -LiteralPath $tmp -Destination $out
    Get-FileHash -LiteralPath $out | Format-List
} finally { Pop-Location }
