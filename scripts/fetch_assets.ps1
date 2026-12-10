<#
.SYNOPSIS
  Rebuild/verify the external asset store from assets/MANIFEST.csv.

.DESCRIPTION
  For each manifest row: if the file exists, verify size and SHA-256.
  If missing and redistribution_allowed is not "no" and source_url is an
  http(s) URL, download it to relative_path, then verify. Rows with
  redistribution_allowed=no are NEVER fetched. Rows without a URL are
  reported as MANUAL (fetch by hand, then re-run to verify hashes).
  Exit code is non-zero if any asset is missing, mismatched, or manual.
#>
[CmdletBinding()]
param(
    [string]$Manifest = ""
)
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $Manifest) { $Manifest = Join-Path $repoRoot "assets\MANIFEST.csv" }
if (-not (Test-Path -LiteralPath $Manifest)) { throw "Manifest not found: $Manifest" }

$rows = Import-Csv -LiteralPath $Manifest
$failures = 0

foreach ($row in $rows) {
    $target = Join-Path $repoRoot $row.relative_path
    $status = ""
    if (Test-Path -LiteralPath $target) {
        $item = Get-Item -LiteralPath $target
        if ($item.Length -ne [long]$row.size_bytes) {
            $status = "MISMATCH size got=$($item.Length) want=$($row.size_bytes)"
        } else {
            $hash = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($hash -ne $row.sha256.ToLowerInvariant()) { $status = "MISMATCH sha256 got=$hash want=$($row.sha256)" }
            else { $status = "OK" }
        }
    } elseif ($row.redistribution_allowed -eq "no") {
        $status = "SKIP-NEVER-FETCH (redistribution_allowed=no)"
    } elseif ($row.source_url -like "http*") {
        $dir = Split-Path -Parent $target
        if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        Invoke-WebRequest -Uri $row.source_url -OutFile $target
        $hash = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant()
        $len = (Get-Item -LiteralPath $target).Length
        if ($len -eq [long]$row.size_bytes -and $hash -eq $row.sha256.ToLowerInvariant()) { $status = "DOWNLOADED+OK" }
        else { $status = "DOWNLOADED-MISMATCH len=$len sha256=$hash" }
    } else {
        $status = "MANUAL (no source_url recorded; fetch by hand then re-run)"
    }
    Write-Output "$($row.asset_id): $status"
    if ($status -notlike "OK*" -and $status -notlike "DOWNLOADED+OK") { $failures++ }
}

if ($failures -gt 0) { Write-Output "RESULT: $failures asset(s) not verified"; exit 1 }
Write-Output "RESULT: all assets verified"
