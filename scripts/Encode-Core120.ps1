# Offline editorial export from the 864 native Unity frames, 24 fps, no audio.
param([switch]$Software)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Push-Location $root
try {
    $base = '.ktdt_cache/core120'
    $out = "$base/renders/Kathmandu-Core120-4K.mp4"
    if (Test-Path -LiteralPath $out) { throw "Preserve the previous film before re-encoding $out" }
    if (!(Select-String -LiteralPath "$base/Fly.log" -Pattern 'KTDT completed HDRP' -Quiet)) {
        throw 'Wait for Unity to confirm the last frame'
    }
    $sequence = Get-ChildItem -LiteralPath "$base/frames" -Filter 'Flight-*.jpg' | Sort-Object Name
    if ($sequence.Count -ne 864) { throw 'Expected 864 frames' }
    for ($i=0; $i -lt 864; $i++) {
        if ($sequence[$i].Name -ne ('Flight-{0:0000}.jpg' -f $i) -or $sequence[$i].Length -lt 150000) {
            throw "Invalid or missing frame $i"
        }
    }
    $codec = @('-c:v','h264_nvenc','-preset','p6','-rc','vbr','-cq','17','-b:v','42M','-maxrate','85M','-bufsize','130M')
    if ($Software) { $codec = @('-c:v','libx264','-threads','6','-preset','fast','-crf','17') }
    $tmp = "$base/Kathmandu-$([Guid]::NewGuid()).mp4"
    $filters = 'scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p,ass=scripts/core120_film.ass,fade=t=in:st=0:d=0.55,fade=t=out:st=35.2:d=0.8'
    ffmpeg -nostdin -hide_banner -loglevel error -framerate 24 -start_number 0 -i "$base/frames/Flight-%04d.jpg" -an -frames:v 864 -vf $filters @codec -color_primaries bt709 -color_trc bt709 -colorspace bt709 -movflags +faststart -metadata 'title=Kathmandu Valley | 120.96 km² study' -metadata 'comment=Unity HDRP. Synthetic traffic. Dallu by Raj, OpenAerialMap, CC BY 4.0. OSM contributors, ODbL. Source details in the accompanying README.' $tmp
    if ($LASTEXITCODE -ne 0) {throw 'Encoder failed. Use -Software if hardware encoding is unavailable.'}
    $s = (ffprobe -v error -select_streams v:0 -show_streams -of json $tmp | ConvertFrom-Json).streams[0]
    if ($s.width -ne 3840 -or $s.height -ne 2160 -or $s.nb_frames -ne 864 -or $s.avg_frame_rate -ne '24/1') {
        throw 'Unexpected output dimensions, count or rate'
    }
    ffmpeg -nostdin -loglevel error -xerror -i $tmp -f null -
    if ($LASTEXITCODE -ne 0) { throw 'Could not decode all frames' }
    Move-Item -LiteralPath $tmp -Destination $out
    Get-FileHash -LiteralPath $out | Format-List
} finally { Pop-Location }
