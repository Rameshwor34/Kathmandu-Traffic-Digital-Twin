<#
.SYNOPSIS
  Downloads the 40 reference PDFs listed in papers.csv into research\literature_review\papers\.

.DESCRIPTION
  Run from the repository root on the owner's machine:

      powershell -ExecutionPolicy Bypass -File research\literature_review\fetch_papers.ps1

  Every URL is the open PDF that was checked on 2026-12-18 (see papers.csv). The script:
    - skips files that already exist (use -Force to download again),
    - rejects anything that does not start with the %PDF header (HTML error pages, bot checks),
    - writes papers\MANIFEST.csv with size and SHA-256 for every file it holds.

  Only the PDFs whose licence allows redistribution are tracked by git (see papers\.gitignore).
  All other PDFs stay on this machine for personal reading and are ignored by git.
  The script never stages, commits or pushes anything.
#>
[CmdletBinding()]
param(
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$csvPath = Join-Path $here 'papers.csv'
$outDir = Join-Path $here 'papers'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

$papers = Import-Csv -Path $csvPath -Encoding UTF8
if ($papers.Count -ne 40) { throw "papers.csv should list 40 papers, found $($papers.Count)" }

# Some publishers refuse requests without a browser-like user agent.
$headers = @{ 'User-Agent' = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) KTDT-literature-fetch' }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$ok = 0; $skipped = 0; $failed = @()
foreach ($p in $papers) {
    $target = Join-Path $outDir ($p.id + '.pdf')
    if ((Test-Path $target) -and -not $Force) { $skipped++; continue }
    $tmp = "$target.part"
    try {
        Invoke-WebRequest -Uri $p.pdf_url -OutFile $tmp -Headers $headers -MaximumRedirection 10 -UseBasicParsing -TimeoutSec 120
        $bytes = [System.IO.File]::ReadAllBytes($tmp)
        $head = [System.Text.Encoding]::ASCII.GetString($bytes, 0, [Math]::Min(5, $bytes.Length))
        if ($head -ne '%PDF-') { throw "not a PDF (starts with '$head'); the site may show a bot check, open it in a browser" }
        Move-Item -Force $tmp $target
        $ok++
        Write-Host ("OK    {0,-26} {1,8:N0} KB" -f $p.id, ($bytes.Length / 1KB))
    } catch {
        if (Test-Path $tmp) { Remove-Item -Force $tmp }
        $failed += [pscustomobject]@{ id = $p.id; url = $p.pdf_url; error = $_.Exception.Message }
        Write-Warning ("FAIL  {0}: {1}" -f $p.id, $_.Exception.Message)
    }
}

# Manifest of what is on disk now (size + SHA-256), so a later check can detect changed files.
$manifest = foreach ($p in $papers) {
    $f = Join-Path $outDir ($p.id + '.pdf')
    if (Test-Path $f) {
        [pscustomobject]@{
            id         = $p.id
            file       = $p.id + '.pdf'
            bytes      = (Get-Item $f).Length
            sha256     = (Get-FileHash -Algorithm SHA256 $f).Hash.ToLower()
            licence    = $p.licence
            commit_pdf = $p.commit_pdf
            source_url = $p.pdf_url
        }
    }
}
$manifest | Export-Csv -NoTypeInformation -Encoding UTF8 -Path (Join-Path $outDir 'MANIFEST.csv')

Write-Host ""
Write-Host "Downloaded: $ok  Already present: $skipped  Failed: $($failed.Count)  On disk: $(@($manifest).Count)/40"
if ($failed.Count -gt 0) {
    Write-Host "Open these in a browser and save them as papers\<id>.pdf:"
    $failed | Format-Table -AutoSize id, url
}
Write-Host ""
Write-Host "PDFs that git will track (licence allows redistribution):"
$papers | Where-Object { $_.commit_pdf -eq 'yes' } | ForEach-Object { Write-Host ("  {0}.pdf  ({1})" -f $_.id, $_.licence) }
