Set-StrictMode -Version Latest

# Windows PowerShell can inherit a module path for a different PowerShell edition.
# Resolve the built-in file and signature tools before any expensive build work.
if ($PSVersionTable.PSVersion.Major -eq 5) {
    Import-Module -Scope Local -ErrorAction Stop -Name (
        Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Utility\Microsoft.PowerShell.Utility.psd1'
    )
    Import-Module -Scope Local -ErrorAction Stop -Name (
        Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1'
    )
}
if ([System.Environment]::OSVersion.Platform -eq [System.PlatformID]::Win32NT) {
    $null = Get-Command Get-FileHash, Get-AuthenticodeSignature -ErrorAction Stop
}

function Resolve-OctoPython {
    param(
        [Parameter(Mandatory = $true)][string]$Root,
        [string]$Python = ""
    )

    $candidate = $Python
    if (-not $candidate) {
        $venvPython = Join-Path $Root ".venv\Scripts\python.exe"
        $candidate = if (Test-Path -LiteralPath $venvPython) { $venvPython } else { "python" }
    }
    $command = Get-Command $candidate -ErrorAction SilentlyContinue
    if (-not $command) {
        throw "Python executable not found: $candidate"
    }
    return $command.Source
}

function Invoke-OctoPython {
    param(
        [Parameter(Mandatory = $true)][string]$Python,
        [Parameter(Mandatory = $true)][string[]]$Arguments,
        [Parameter(Mandatory = $true)][string]$Description
    )

    & $Python @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Description failed with exit code $LASTEXITCODE"
    }
}

function Get-OctoVersion {
    param(
        [Parameter(Mandatory = $true)][string]$Root,
        [Parameter(Mandatory = $true)][string]$Python,
        [string]$RequestedVersion = ""
    )

    Push-Location $Root
    try {
        $output = & $Python -c "from octobrowse.version import __version__; print(__version__)"
        if ($LASTEXITCODE -ne 0) {
            throw "Could not read octobrowse.version with exit code $LASTEXITCODE"
        }
    }
    finally {
        Pop-Location
    }
    $detected = ([string]($output | Select-Object -Last 1)).Trim()
    if ($detected -notmatch '^\d+\.\d+(?:\.\d+)?$') {
        throw "Application version '$detected' is not a supported numeric release version."
    }
    if ($RequestedVersion -and $RequestedVersion -ne $detected) {
        throw "Requested version $RequestedVersion does not match application version $detected."
    }
    return $detected
}

function Assert-OctoX64Python {
    param([Parameter(Mandatory = $true)][string]$Python)

    $architecture = & $Python -c "import struct, sysconfig; print('{}:{}'.format(sysconfig.get_platform(), struct.calcsize('P') * 8))"
    if ($LASTEXITCODE -ne 0) {
        throw "Could not determine Python architecture."
    }
    $architecture = ([string]$architecture).Trim()
    if ($architecture -notin @("win-amd64:64", "win_amd64:64")) {
        throw "This release pipeline currently targets x64 Windows; Python reported $architecture."
    }
    return $architecture
}

function Remove-OctoBuildPath {
    param(
        [Parameter(Mandatory = $true)][string]$Root,
        [Parameter(Mandatory = $true)][string]$Path
    )

    $rootFull = [IO.Path]::GetFullPath($Root).TrimEnd('\') + '\'
    $targetFull = [IO.Path]::GetFullPath($Path)
    if (-not $targetFull.StartsWith($rootFull, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to remove a path outside the repository: $targetFull"
    }
    if (Test-Path -LiteralPath $targetFull) {
        Remove-Item -LiteralPath $targetFull -Recurse -Force
    }
}

function Write-OctoVersionFile {
    param(
        [Parameter(Mandatory = $true)][string]$Version,
        [Parameter(Mandatory = $true)][string]$Path
    )

    $parts = @($Version.Split('.') | ForEach-Object { [int]$_ })
    while ($parts.Count -lt 4) { $parts += 0 }
    $tuple = ($parts[0..3] -join ', ')
    $versionString = ($parts[0..3] -join '.')
    $directory = Split-Path -Parent $Path
    New-Item -ItemType Directory -Path $directory -Force | Out-Null
    $content = @"
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=($tuple),
    prodvers=($tuple),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040904B0',
        [
          StringStruct('CompanyName', 'OctoBrowse'),
          StringStruct('FileDescription', 'OctoBrowse desktop web browser'),
          StringStruct('FileVersion', '$versionString'),
          StringStruct('InternalName', 'OctoBrowse'),
          StringStruct('LegalCopyright', 'Copyright (c) 2026 OctoBrowse contributors'),
          StringStruct('OriginalFilename', 'OctoBrowse.exe'),
          StringStruct('ProductName', 'OctoBrowse'),
          StringStruct('ProductVersion', '$versionString')
        ]
      )
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@
    Set-Content -LiteralPath $Path -Value $content -Encoding UTF8
}

function Install-OctoBuildDependencies {
    param(
        [Parameter(Mandatory = $true)][string]$Root,
        [Parameter(Mandatory = $true)][string]$Python
    )

    Invoke-OctoPython -Python $Python -Arguments @(
        "-m", "pip", "install", "-r", (Join-Path $Root "requirements.txt"), "pyinstaller>=6.10"
    ) -Description "Build dependency installation"
}

function Get-OctoPyInstallerArguments {
    param(
        [Parameter(Mandatory = $true)][string]$Root,
        [Parameter(Mandatory = $true)][string]$VersionFile,
        [string]$Python = ""
    )

    $Python = Resolve-OctoPython -Root $Root -Python $Python
    $inputReport = & $Python -I -B (Join-Path $Root "packaging\verify_frozen.py") --cortex-inputs
    if ($LASTEXITCODE -ne 0) {
        throw "Cortex model, runtime, or frozen evaluation input verification failed."
    }
    $verified = $inputReport | ConvertFrom-Json
    $native = @()
    if ($verified.adapter_sha256) {
        $native = @("--add-binary", ((Join-Path $Root "build\cortex_native\octo_pico.dll") + ";cortex_native"))
    }
    return @(
        "--noconfirm",
        "--clean",
        "--log-level", "WARN",
        "--windowed",
        "--noupx",
        "--icon", (Join-Path $Root "assets\octobrowse.ico"),
        "--version-file", $VersionFile,
        "--add-data", ((Join-Path $Root "assets") + ";assets"),
        "--add-data", ((Join-Path $Root "examples\mv3_hello") + ";examples\mv3_hello"),
        "--add-data", ((Join-Path $Root "examples\estuary.html") + ";examples"),
        "--add-data", ((Join-Path $Root "examples\harbor.html") + ";examples"),
        "--add-data", ((Join-Path $Root "native\cortex\upstream\LICENSE") + ";native\cortex\upstream"),
        "--add-data", ((Join-Path $Root "octobrowse\cortex\data\browser.pico") + ";octobrowse\cortex\data"),
        "--add-data", ((Join-Path $Root "octobrowse\cortex\data\golden.json") + ";octobrowse\cortex\data"),
        "--add-data", ((Join-Path $Root "research\cortex\weights\selector.json") + ";research\cortex\weights"),
        "--additional-hooks-dir", (Join-Path $Root "packaging\hooks"),
        # These are imported at runtime by octobrowse/optional_deps.py so they
        # stay off the cold-start path. PyInstaller cannot see a runtime import,
        # so without these flags AI, text-to-speech, voice and plugin
        # networking would break in the frozen build only. Keep this list in
        # sync with DEFERRED in tests/test_optional_deps.py, which asserts it.
        "--hidden-import", "openai",
        "--hidden-import", "gtts",
        "--hidden-import", "speech_recognition",
        "--hidden-import", "requests",
        "--hidden-import", "cryptography.fernet",
        "--exclude-module", "cv2",
        "--exclude-module", "numpy",
        "--exclude-module", "pocketsphinx"
    ) + $native
}

function Assert-OctoEmbeddedVersion {
    param(
        [Parameter(Mandatory = $true)][System.IO.FileInfo]$Item,
        [Parameter(Mandatory = $true)][string]$Version
    )
    $parts = @($Version.Split('.'))
    while ($parts.Count -lt 4) { $parts += "0" }
    $expected = $parts -join '.'
    foreach ($field in @("ProductVersion", "FileVersion")) {
        $actual = ([string]$Item.VersionInfo.$field).Trim()
        if ($actual -ne $expected) {
            throw "$($Item.Name) $field '$actual' does not match '$expected'."
        }
    }
}

function Assert-OctoExecutableMetadata {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Version
    )

    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "Expected executable was not produced: $Path"
    }
    $item = Get-Item -LiteralPath $Path
    Assert-OctoEmbeddedVersion -Item $item -Version $Version
    if ($item.Length -lt 1MB) {
        throw "Executable is unexpectedly small: $($item.Length) bytes."
    }
    return $item
}

function Get-OctoReleaseAssets {
    # Resolve one specific set of reports. Never mix the generic manifest
    # of an older release with a pair of freshly built executables.
    param(
        [Parameter(Mandatory = $true)][string]$ReleaseDir,
        [Parameter(Mandatory = $true)][string]$Version,
        [switch]$VersionedReports
    )

    $prefix = if ($VersionedReports) { "OctoBrowse-$Version-" } else { "" }
    $manifestPath = Join-Path $ReleaseDir "${prefix}build-manifest.json"
    $checksumsPath = Join-Path $ReleaseDir "${prefix}SHA256SUMS.txt"
    $report = Get-Content -LiteralPath $manifestPath -Encoding UTF8 -Raw -ErrorAction Stop | ConvertFrom-Json
    if ($report.product -cne "OctoBrowse" -or $report.version -ne $Version) {
        throw "Expected OctoBrowse $Version in $manifestPath. Check -VersionedReports."
    }
    $lines = @(Get-Content -LiteralPath $checksumsPath -Encoding ASCII -ErrorAction Stop)
    $paths = foreach ($name in @("OctoBrowse-$Version.exe", "OctoBrowse-$Version-Setup.exe")) {
        $path = Join-Path $ReleaseDir $name
        $item = Assert-OctoExecutableMetadata -Path $path -Version $Version
        $records = @($report.artifacts | Where-Object { $_.file -ceq $name })
        $matching = @($lines | Where-Object { $_.EndsWith("  $name", [StringComparison]::Ordinal) })
        $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash
        if ($records.Count -ne 1 -or $records[0].bytes -ne $item.Length -or $records[0].sha256 -ne $hash -or
            $matching.Count -ne 1 -or $matching[0] -ne "$hash  $name") {
            throw "The release manifest, checksum list and $name must agree."
        }
        $path
    }
    return @($paths) + @($checksumsPath, $manifestPath)
}
