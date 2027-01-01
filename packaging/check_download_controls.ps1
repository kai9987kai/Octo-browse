# Synthetic bytes only. The verifier must never launch a program.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSVersion.Major -eq 5) {
    Import-Module -Scope Local -ErrorAction Stop -Name (
        Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Utility\Microsoft.PowerShell.Utility.psd1'
    )
}
$check = Join-Path $PSScriptRoot 'verify_downloads.ps1'
$location = [System.IO.Path]::GetTempPath()
$root = Join-Path $location ("Octo checksum [test] " + [guid]::NewGuid().ToString('N'))
$null = [System.IO.Directory]::CreateDirectory($root)
$manifest = Join-Path $root 'SHA256SUMS.txt'
$names = @('OctoBrowse-4.5.exe', 'OctoBrowse-4.5-Setup.exe', 'OctoBrowse-4.5-source.zip')
function Assert-OctoBadManifest {
    param([string[]]$Lines)
    [System.IO.File]::WriteAllLines($manifest, $Lines, [System.Text.Encoding]::ASCII)
    try { $null = & $check -Directory $root }
    catch { return }
    throw 'Accepted a damaged set of downloads.'
}

try {
    $lines = foreach ($name in $names) {
        $path = Join-Path $root $name
        [System.IO.File]::WriteAllText($path, "Fictional content for $name")
        $hash = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
        "$hash  $name"
    }
    [System.IO.File]::WriteAllLines($manifest, $lines, [System.Text.Encoding]::ASCII)
    $result = @(& $check -Directory $root)
    if ($result.Count -ne 3 -or $false -in $result.Match) { throw 'Failed to verify complete fixture.' }
    foreach ($part in @('Portable', 'Installer', 'Source')) {
        $single = @(& $check -Directory $root -Part $part)
        if ($single.Count -ne 1 -or -not $single[0].Match) { throw 'Partial selection failed.' }
    }
    Assert-OctoBadManifest -Lines $lines[0..1]
    Assert-OctoBadManifest -Lines ($lines + $lines[0])
    Assert-OctoBadManifest -Lines @($lines[0], $lines[1], ($lines[2].Replace('  Octo', '  ../Octo')))
    Assert-OctoBadManifest -Lines @($lines[0], $lines[1], ('0' * 4097))
    Assert-OctoBadManifest -Lines @($lines[0], $lines[1], 'bad line')
    [System.IO.File]::AppendAllText((Join-Path $root $names[1]), 'changed')
    Assert-OctoBadManifest -Lines $lines
    $single = & $check -Directory $root -Part Source
    if ($single.File -ne $names[2]) { throw 'Wrong download checked.' }
    Write-Host 'Verified complete and partial downloads. Rejected six damaged fixtures.'
}
finally {
    foreach ($name in ($names + 'SHA256SUMS.txt')) {
        $file = Join-Path $root $name
        if (Test-Path -LiteralPath $file -PathType Leaf) {
            Remove-Item -LiteralPath $file
        }
    }
    [System.IO.Directory]::Delete($root, $false)
}
