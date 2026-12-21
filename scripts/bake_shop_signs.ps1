# Render generic shop and bus signs with the Windows Devanagari text shaper.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$folder = Join-Path $PSScriptRoot '../unity/KTDT/Assets/StreamingAssets/Valley'
[System.IO.Directory]::CreateDirectory($folder) | Out-Null
$labels = 'चिया पसल','खाजा घर','किराना पसल','मोमो घर','फलफूल','पुस्तक पसल','कपडा पसल','औषधि पसल'
$palette = '#89382C','#1B5053','#28567F','#9C4A24','#3F642D','#514269','#803D55','#116453'
$bitmap = [System.Drawing.Bitmap]::new(1024,1024)
$gfx = [System.Drawing.Graphics]::FromImage($bitmap)
$font = [System.Drawing.Font]::new('Nirmala UI',83,[System.Drawing.FontStyle]::Bold,[System.Drawing.GraphicsUnit]::Pixel)
$format = [System.Drawing.StringFormat]::new()
$format.Alignment = $format.LineAlignment = [System.Drawing.StringAlignment]::Center
$gfx.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
try {
    if ($font.Name -ne 'Nirmala UI') { throw 'The Nirmala UI font is required.' }
    for ($i=0; $i -lt $labels.Length; $i++) {
        $y = $i*128
        $brush = [System.Drawing.SolidBrush]::new([System.Drawing.ColorTranslator]::FromHtml($palette[$i]))
        $gfx.FillRectangle($brush,0,$y,1024,128)
        $brush.Dispose()
        $gfx.FillRectangle([System.Drawing.Brushes]::Wheat,18,($y+7),988,4)
        $gfx.FillRectangle([System.Drawing.Brushes]::Wheat,18,($y+117),988,4)
        $rect = [System.Drawing.RectangleF]::new(0,$y,1024,128)
        $gfx.DrawString($labels[$i],$font,[System.Drawing.Brushes]::FloralWhite,$rect,$format)
    }
    $bitmap.Save((Join-Path $folder 'signs.png'),[System.Drawing.Imaging.ImageFormat]::Png)
    # Two horizontal panels, front above rear. The buses use synthetic trips.
    $labels = 'उपत्यका यातायात','दूरी कायम गरौँ'
    $gfx.Clear([System.Drawing.Color]::FromArgb(19,40,57))
    for ($i=0; $i -lt 2; $i++) {
        $y = $i*512
        $gfx.FillRectangle([System.Drawing.Brushes]::Goldenrod,10,($y+10),1004,10)
        $gfx.FillRectangle([System.Drawing.Brushes]::Goldenrod,10,($y+492),1004,10)
        $gfx.ResetTransform()
        $gfx.TranslateTransform(0,$y)
        $gfx.ScaleTransform(1.25,3.1)
        $rect = [System.Drawing.RectangleF]::new(0,0,819,165)
        $gfx.DrawString($labels[$i],$font,[System.Drawing.Brushes]::FloralWhite,$rect,$format)
        $gfx.ResetTransform()
    }
    $bitmap.Save((Join-Path $folder 'bus-panels.png'),[System.Drawing.Imaging.ImageFormat]::Png)
} finally {
    $gfx.Dispose()
    $bitmap.Dispose()
    $font.Dispose()
    $format.Dispose()
}
