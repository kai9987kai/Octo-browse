<#
.SYNOPSIS
Compare OctoBrowse downloads with a trusted SHA256SUMS.txt. Runs no downloaded program.
.DESCRIPTION
Use a checksum file you trust. Matching a checksum supplied alongside a file
can detect accidental corruption but does not establish who published it.
By default all three files are required. Use -Part Portable, Installer or
Source for a partial download. Works in Windows PowerShell 5.1 and PowerShell 7.
#>
[CmdletBinding()]
param(
    [string]$Directory = $PSScriptRoot,
    [ValidatePattern('^[0-9]{1,4}\.[0-9]{1,4}(\.[0-9]{1,4})?$')]
    [string]$Version = '4.6',
    [ValidateSet('All', 'Portable', 'Installer', 'Source')]
    [string]$Part = 'All'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSVersion.Major -eq 5) {
    # Keep this verifier self-contained even when invoked from PowerShell 7.
    Import-Module -Scope Local -ErrorAction Stop -Name (
        Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Utility\Microsoft.PowerShell.Utility.psd1'
    )
}

function Get-OctoDownloadFile {
    param([System.IO.DirectoryInfo]$Folder, [string]$Name)
    $item = Get-Item -LiteralPath (Join-Path $Folder.FullName $Name) -Force
    if (($item -isnot [System.IO.FileInfo]) -or ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint)) {
        throw "Expected a regular file: $Name"
    }
    return $item
}

$folder = Get-Item -LiteralPath $Directory -Force
if ($folder -isnot [System.IO.DirectoryInfo]) {
    throw 'Choose a directory of downloads.'
}
$files = [ordered]@{
    Portable = "OctoBrowse-$Version.exe"
    Installer = "OctoBrowse-$Version-Setup.exe"
    Source = "OctoBrowse-$Version-source.zip"
}
$manifest = Get-OctoDownloadFile -Folder $folder -Name 'SHA256SUMS.txt'
if ($manifest.Length -gt 4096) { throw 'Unexpected checksum file size.' }
$expected = @{}
foreach ($line in [System.IO.File]::ReadAllLines($manifest.FullName)) {
    if ($line -cnotmatch '^([A-Fa-f0-9]{64})  ([A-Za-z0-9.-]+)$') {
        throw 'Malformed checksum line.'
    }
    $name = $Matches[2]
    if ($files.Values -cnotcontains $name -or $expected.ContainsKey($name)) {
        throw 'Unexpected or duplicate file in SHA256SUMS.txt.'
    }
    $expected[$name] = $Matches[1]
}
if ($expected.Count -ne $files.Count) { throw 'Expected one checksum per package.' }

# Paths come from the three fixed names above, never from a manifest path.
$results = foreach ($key in $files.Keys) {
    if ($Part -ne 'All' -and $Part -ne $key) { continue }
    $name = $files[$key]
    $item = Get-OctoDownloadFile -Folder $folder -Name $name
    $hash = (Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash
    if ($hash -ne $expected[$name]) { throw "SHA-256 mismatch for $name" }
    [PSCustomObject]@{ File = $name; Bytes = $item.Length; SHA256 = $hash; Match = $true }
}
$results
